import os
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
import threading

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False

# Global state for RAG module (lazy-loaded)
rag_module = None
rag_loading = False
rag_error = None


def load_rag_module():
    """Load RAG module on demand to save memory"""
    global rag_module, rag_loading, rag_error
    
    if rag_module is not None or rag_loading:
        return
    
    rag_loading = True
    try:
        from rag import ask_question
        rag_module = ask_question
        print("✓ RAG module loaded successfully")
    except ImportError as e:
        rag_error = f"Could not import RAG module: {e}"
        print(f"✗ {rag_error}")
    except Exception as e:
        rag_error = f"Error loading RAG module: {e}"
        print(f"✗ {rag_error}")
    finally:
        rag_loading = False


@app.route('/')
def home():
    """Home page"""
    rag_available = rag_module is not None
    return render_template('index.html', rag_available=rag_available)


@app.route('/api/ask', methods=['POST'])
def api_ask():
    """API endpoint for asking questions"""
    try:
        data = request.json
        question = data.get('question', '').strip()
        
        if not question:
            return jsonify({'error': 'Question cannot be empty'}), 400
        
        # Load RAG module if not already loaded
        if rag_module is None and not rag_loading:
            load_rag_module()
        
        if rag_module is None:
            error_msg = rag_error or 'RAG system is not available'
            return jsonify({'error': error_msg}), 503
        
        # Get answer from RAG system
        try:
            answer, docs = rag_module(question)
        except Exception as e:
            return jsonify({'error': f'Error processing question: {str(e)}'}), 500
        
        # Extract source information
        sources = []
        shown = set()
        
        for doc in docs:
            source = doc.metadata.get("source", "Unknown")
            page = doc.metadata.get("page", "Unknown")
            
            if (source, page) not in shown:
                sources.append({
                    'source': source,
                    'page': str(page)
                })
                shown.add((source, page))
        
        return jsonify({
            'answer': answer,
            'sources': sources,
            'status': 'success'
        })
    
    except Exception as e:
        return jsonify({
            'error': f'Error: {str(e)}',
            'status': 'error'
        }), 500


@app.route('/health')
def health():
    """Health check endpoint for Render"""
    rag_available = rag_module is not None
    return jsonify({
        'status': 'healthy',
        'rag_available': rag_available,
        'rag_loading': rag_loading,
        'rag_error': rag_error
    })


if __name__ == '__main__':
    # Get port from environment or use default
    port = int(os.getenv('PORT', 5000))
    
    # Run Flask app
    app.run(
        host='0.0.0.0',
        port=port,
        debug=False  # Set to False for production
    )