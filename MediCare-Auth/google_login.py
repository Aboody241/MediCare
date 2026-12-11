"""Desktop OAuth uses the team's client, the system browser and a loopback callback."""
import os
import secrets

CLIENT_FILE = os.environ.get("MEDICARE_GOOGLE_CLIENT_FILE")


def verify_google_account():
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(
        CLIENT_FILE, scopes=["openid", "https://www.googleapis.com/auth/userinfo.email"],
        autogenerate_code_verifier=True)
    if flow.client_type != "installed":
        raise ValueError("A Desktop app OAuth client is required.")
    nonce = secrets.token_urlsafe(32)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=120,
                                        nonce=nonce, authorization_prompt_message=None)
    claims = verify_oauth2_token(credentials.id_token, Request(), flow.client_config["client_id"])
    if claims.get("nonce") != nonce or claims.get("email_verified") is not True:
        raise ValueError("Google account verification failed.")
    return claims["sub"], claims["email"]
