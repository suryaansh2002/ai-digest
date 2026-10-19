"""Schedule one-off WhatsApp messages sent from the owner's own number.

The server side (main.py, mounted at /wa) only stores messages and starts a child process when
one is due. Everything that touches WhatsApp — the neonize/whatsmeow Go library — runs in that
child (send.py), so its memory and any FFI crash stay out of the shared uvicorn process.
"""
