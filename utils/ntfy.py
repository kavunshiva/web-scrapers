"""Phone push notifications via ntfy (https://ntfy.sh).

Subscribe to your topic in the ntfy app, then set NTFY_TOPIC to the same
name. Topics on ntfy.sh are public to anyone who knows the name, so pick an
unguessable one. NTFY_SERVER can point at a self-hosted instance.
"""

import json
import os
import urllib.request

# The JSON API takes priority as an integer, not a name.
PRIORITIES = {'min': 1, 'low': 2, 'default': 3, 'high': 4, 'max': 5, 'urgent': 5}


def send_push(title, message, priority='default', tags=(), click=None):
    """Publish a notification. Returns False (without raising) if NTFY_TOPIC
    is unset; raises on HTTP/network errors so callers can report them."""
    topic = os.environ.get('NTFY_TOPIC')
    if not topic:
        print('NTFY_TOPIC not set: skipping push notification.')
        return False

    # JSON publishing (rather than X-Title etc. headers) avoids header
    # encoding problems with non-ASCII text.
    payload = {
        'topic': topic,
        'title': title,
        'message': message,
        'priority': PRIORITIES[priority],
        'tags': list(tags),
    }
    if click:
        payload['click'] = click

    req = urllib.request.Request(
        os.environ.get('NTFY_SERVER', 'https://ntfy.sh').rstrip('/') + '/',
        data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=15):
        pass
    return True
