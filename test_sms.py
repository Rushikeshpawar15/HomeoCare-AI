"""Send one test SMS:  python test_sms.py 9876543210"""
import sys

from dotenv import load_dotenv

load_dotenv(override=True)
from practice import send_sms  # noqa: E402

if len(sys.argv) < 2:
    sys.exit("Usage: python test_sms.py <mobile number>")
print("Result:", send_sms(sys.argv[1], "Test message from your clinic app."))
