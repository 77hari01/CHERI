import os

# Some tool on this PC sets SSLKEYLOGFILE to a path Python cannot write to,
# which crashes the HTTP client when it starts. CHERI does not need it.
os.environ.pop("SSLKEYLOGFILE", None)