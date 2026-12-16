"""
check_whatsapp.py - tells you in plain words which WhatsApp step works and which one does not.

    python check_whatsapp.py                      # steps 1-2 (settings + token)
    python check_whatsapp.py 03007654321          # also sends a real test message to that number
    python check_whatsapp.py 03007654321 https://your-ngrok-link.ngrok-free.app   # also checks the webhook
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("PARENTCARE_DB", os.path.join(HERE, "check_tmp.db"))
sys.path.insert(0, HERE)

import requests  # noqa: E402

from member4 import whatsapp  # noqa: E402  (this also loads your .env)


def say(ok, text):
    print(("  OK    " if ok else "  FAIL  ") + text)
    return ok


def main():
    phone = sys.argv[1] if len(sys.argv) > 1 else None
    public = sys.argv[2].rstrip("/") if len(sys.argv) > 2 else None
    print("\nWhatsApp check\n")

    # Step 1 - are the values in .env?
    token, pid = os.environ.get("WHATSAPP_TOKEN"), os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
    if not say(bool(token and pid), "Step 1: .env has WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID"):
        print("        -> Copy .env.example to .env and paste the two values from Meta -> WhatsApp -> API Setup.")
        return
    if not os.environ.get("WHATSAPP_VERIFY_TOKEN"):
        print("  NOTE  WHATSAPP_VERIFY_TOKEN is empty (needed later, only for receiving messages).")

    # Step 2 - does Meta accept the token?
    try:
        r = requests.get(f"{whatsapp.GRAPH}/{pid}", params={"fields": "display_phone_number,verified_name"},
                         headers={"Authorization": f"Bearer {token}"}, timeout=15)
    except requests.RequestException as e:
        say(False, f"Step 2: could not reach Meta ({e})")
        print("        -> Check your internet connection.")
        return
    if r.status_code == 200:
        say(True, f"Step 2: token works (bot number: {r.json().get('display_phone_number', '?')})")
    else:
        say(False, f"Step 2: Meta refused the token (HTTP {r.status_code})")
        try:
            print("        Meta says:", r.json()["error"]["message"])
        except (ValueError, KeyError):
            pass
        print("        -> The temporary token lasts only 24 hours. Copy a fresh one from API Setup, "
              "and check the Phone number ID is the long ID (not the phone number).")
        return

    # Step 3 - real message
    if not phone:
        print("\n  Next: run again with your number to send a real test message:\n"
              "        python check_whatsapp.py 03007654321\n")
        return
    sent = whatsapp.send_text(phone, "Test from Parent Care Companion. If you can read this, sending works.")
    say(sent, f"Step 3: test message to {phone}")
    if not sent:
        print("        -> Is this number added under API Setup -> To -> Manage phone number list and verified?\n"
              "        -> Did you send 'hi' to the Meta test number from that phone first (24-hour rule)?\n"
              "        -> The exact reason is in the log; run:  python -c \"import logging;"
              "logging.basicConfig(level=logging.INFO);from member4 import whatsapp;"
              f"whatsapp.send_text('{phone}','x')\"")

    # Step 4 - webhook
    if public:
        try:
            h = requests.get(public + "/health", timeout=15)
            say(h.status_code == 200 and h.json().get("ok") is True, f"Step 4: webhook server reachable at {public}")
            if h.status_code != 200:
                print("        -> Is `uvicorn member4.webhook:app --port 8000` running, and does ngrok point to port 8000?")
        except (requests.RequestException, ValueError) as e:
            say(False, f"Step 4: could not open {public}/health ({e})")
            print("        -> Start uvicorn first, then ngrok, then paste the ngrok https link here.")
        else:
            print(f"        In Meta -> Configuration -> Callback URL use:  {public}/webhook")
    print()


if __name__ == "__main__":
    main()
