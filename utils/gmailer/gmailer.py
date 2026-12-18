import pickle
import os.path
from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
import base64
from email.mime.text import MIMEText
from googleapiclient import errors
import os

# Send-only: this token can't read, modify or delete mail.
# If modifying these scopes, re-run `python gmailer.py --auth`.
SCOPES = ['https://www.googleapis.com/auth/gmail.send']
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = f'{CURRENT_DIR}/token.pickle'
CREDENTIALS_PATH = f'{CURRENT_DIR}/credentials.json'
AUTH_PORT = 8080

AUTH_HELP = (
    'Gmail token is missing or no longer valid. Re-authorize by running '
    '`python gmailer.py --auth` (see its --help).'
)


class GMailer:
    def __init__(self):
        self.service = build('gmail', 'v1', credentials=self.set_creds())


    def set_creds(self):
        """Load and, if needed, refresh the saved token. Never starts the
        interactive sign-in: unattended cron runs would hang waiting for a
        browser that never comes. Raises RuntimeError instead."""
        creds = None
        if os.path.exists(TOKEN_PATH):
            with open(TOKEN_PATH, 'rb') as token:
                creds = pickle.load(token)
        if creds and creds.valid:
            return creds
        if not (creds and creds.expired and creds.refresh_token):
            raise RuntimeError(AUTH_HELP)
        try:
            creds.refresh(Request())
        except RefreshError as error:
            # e.g. invalid_grant: revoked, or expired because the OAuth app
            # is in "Testing" status (refresh tokens last 7 days there).
            raise RuntimeError(f'{AUTH_HELP} ({error})') from error
        save_creds(creds)
        return creds


    def create_message(self, sender, to, subject, message_text):
        """Create a message for an email.

        Args:
            sender: Email address of the sender.
            to: Email address of the receiver.
            subject: The subject of the email message.
            message_text: The text of the email message.

        Returns:
            An object containing a base64url encoded email object.
        """
        message = MIMEText(message_text)
        message['to'] = to
        message['from'] = sender
        message['subject'] = subject
        return {
            'raw': (
                base64
                    .urlsafe_b64encode(message.as_string().encode())
                    .decode('ascii')
            )
        }


    def send_message(self, user_id, message):
        """Send an email message.

        Args:
            service: Authorized Gmail API service instance.
            user_id: User's email address. The special value "me"
            can be used to indicate the authenticated user.
            message: Message to be sent.

        Returns:
            Sent Message.
        """
        try:
            message = (
                self.service
                    .users()
                    .messages()
                    .send(userId=user_id, body=message)
                    .execute()
            )
            print(f"Message ID: {message['id']}")
            return message
        except errors.HttpError as error:
            print(f'An error occurred: {error}')


def save_creds(creds):
    # Created owner-only: the refresh token is a long-lived secret.
    fd = os.open(TOKEN_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)  # also tighten a pre-existing file
    with os.fdopen(fd, 'wb') as token:
        pickle.dump(creds, token)


def authorize(port=AUTH_PORT):
    """Interactive one-time sign-in. Listens on 0.0.0.0:<port> and prints the
    consent URL instead of opening a browser, so it also works inside a
    container/sandbox whose port is forwarded to the host."""
    flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
    creds = flow.run_local_server(
        host='localhost',
        bind_addr='0.0.0.0',
        port=port,
        open_browser=False,
        authorization_prompt_message=(
            'Open this URL in your browser and approve send-only access:\n'
            '{url}\n'
        ),
        success_message='Gmail authorized for coop_cron. You can close this tab.',
    )
    save_creds(creds)
    print(f'Saved token to {TOKEN_PATH}')


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(
        description='Gmail sender for coop_cron.',
        epilog=(
            'Sandbox/container: forward the port from the host first, e.g. '
            '`sbx port publish <sandbox> 8080:8080`, then open the printed '
            'URL in the host browser.'
        ),
    )
    parser.add_argument('--auth', action='store_true',
                        help='run the one-time browser sign-in')
    parser.add_argument('--port', type=int, default=AUTH_PORT,
                        help=f'local port for the sign-in redirect '
                             f'(default {AUTH_PORT})')
    parser.add_argument('--test', metavar='TO',
                        help='send a test email to this address')
    args = parser.parse_args()

    if args.auth:
        authorize(args.port)
    if args.test:
        mailer = GMailer()
        mailer.send_message('me', mailer.create_message(
            'me', args.test, 'coop_cron test email',
            'If you can read this, Gmail notifications work.',
        ))
    if not (args.auth or args.test):
        parser.print_help()
