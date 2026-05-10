import os
import webbrowser
import httpx
import asyncio
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from mcp.server.fastmcp import FastMCP, Context
from mcp.types import TextContent

class CallbackHandler(BaseHTTPRequestHandler):
    client_id: str = ""
    client_secret: str = ""
    tokens: dict = {}
    error: str | None = None

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if "code" in params:
            code = params["code"][0]
            try:
                # Exchange code for token synchronously inside the handler
                import httpx
                response = httpx.post(
                    "https://www.strava.com/oauth/token",
                    data={
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "code": code,
                        "grant_type": "authorization_code",
                    },
                )
                response.raise_for_status()
                self.tokens = response.json()
                
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                
                refresh_token = self.tokens.get("refresh_token")
                
                self.wfile.write(f"""
                    <html>
                    <head>
                        <style>
                            body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; line-height: 1.6; color: #333; max-width: 800px; margin: 40px auto; padding: 20px; text-align: left; }}
                            .card {{ background: #f4f7f6; border-radius: 8px; padding: 20px; border-left: 5px solid #fc4c02; margin-top: 20px; }}
                            pre {{ background: #222; color: #fff; padding: 15px; border-radius: 5px; overflow-x: auto; font-family: "SF Mono", Monaco, Consolas, monospace; font-size: 13px; }}
                            .success-header {{ text-align: center; margin-bottom: 40px; }}
                            .success-icon {{ color: #2ecc71; font-size: 48px; display: block; margin-bottom: 10px; }}
                            h2, h3 {{ color: #fc4c02; }}
                            .env-label {{ font-weight: bold; color: #666; font-size: 12px; text-transform: uppercase; margin-bottom: 5px; display: block; }}
                            .copy-hint {{ font-size: 12px; color: #666; font-style: italic; }}
                            code {{ background: #eee; padding: 2px 4px; border-radius: 4px; }}
                        </style>
                    </head>
                    <body>
                        <div class="success-header">
                            <span class="success-icon">&#x2705;</span>
                            <h2>Authorization successful!</h2>
                            <p>You have successfully authenticated with Strava. You can now close this window.</p>
                        </div>
                        
                        <h3>1. Local Setup (.env)</h3>
                        <p>Copy the following block into your <code>.env</code> file in the project root:</p>
                        <div class="card">
                            <span class="env-label">Your .env content:</span>
                            <pre>STRAVA_CLIENT_ID={self.client_id}
STRAVA_CLIENT_SECRET={self.client_secret}
STRAVA_REFRESH_TOKEN={refresh_token}</pre>
                        </div>

                        <h3>2. Kubernetes Setup (Secret)</h3>
                        <p>If you are deploying this server to Kubernetes, run the following command to create the required Secret:</p>
                        <div class="card">
                            <span class="env-label">Kubectl Command:</span>
                            <pre>kubectl create secret generic strava-mcp-server-secret \\
  --from-literal=STRAVA_CLIENT_ID={self.client_id} \\
  --from-literal=STRAVA_CLIENT_SECRET={self.client_secret} \\
  --from-literal=STRAVA_REFRESH_TOKEN={refresh_token}</pre>
                        </div>

                        <p style="margin-top: 40px; font-size: 14px; color: #666; text-align: center;">
                            &mdash; Strava MCP Server Authorization Helper &mdash;
                        </p>
                    </body>
                    </html>
                """.encode("utf-8"))
            except Exception as e:
                self.error = str(e)
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error exchanging token: {e}".encode())
        else:
            error_msg = params.get("error", ["unknown"])[0]
            self.send_response(400)
            self.end_headers()
            self.wfile.write(f"Error: {error_msg}".encode())

    def log_message(self, format, *args):
        pass  # Suppress server logs

def register(mcp: FastMCP, strava) -> None:
    @mcp.tool()
    async def get_new_oauth_token(ctx: Context) -> list[TextContent]:
        """
        Start the interactive Strava OAuth2 authorization flow.
        This opens a browser window for the user to log in and authorize the app.
        It then intercepts the redirect locally, obtains the token, and returns the tokens.
        """
        client_id = os.getenv("STRAVA_CLIENT_ID")
        client_secret = os.getenv("STRAVA_CLIENT_SECRET")
        if not client_id or not client_secret:
            return [TextContent(type="text", text="Error: Missing STRAVA_CLIENT_ID or STRAVA_CLIENT_SECRET in .env")]

        # Configure handler with credentials
        CallbackHandler.client_id = client_id
        CallbackHandler.client_secret = client_secret
        CallbackHandler.tokens = {}
        CallbackHandler.error = None

        redirect_uri = "http://localhost:8765/callback"
        scopes = "profile:read_all,activity:read_all,activity:read,profile:write"

        auth_url = (
            f"https://www.strava.com/oauth/authorize"
            f"?client_id={client_id}"
            f"&redirect_uri={redirect_uri}"
            f"&response_type=code"
            f"&approval_prompt=force"
            f"&scope={scopes}"
        )

        await ctx.info("Opening browser for Strava Authorization...")
        webbrowser.open(auth_url)

        await ctx.info("Waiting for you to log in and authorize (Browser opened on your computer)...")
        server = HTTPServer(("localhost", 8765), CallbackHandler)
        
        # Run handle_request in a separate thread so it doesn't block the async event loop
        await asyncio.to_thread(server.handle_request)

        if CallbackHandler.error:
            return [TextContent(type="text", text=f"Error during token exchange: {CallbackHandler.error}")]

        if not CallbackHandler.tokens:
            return [TextContent(type="text", text="Error: No tokens received.")]

        await ctx.info("Tokens received successfully.")
        
        refresh_token = CallbackHandler.tokens.get("refresh_token")
        
        # Update the .env file if it exists
        env_msg = ""
        try:
            env_path = ".env"
            if os.path.exists(env_path):
                with open(env_path, "r") as f:
                    lines = f.readlines()
                with open(env_path, "w") as f:
                    found = False
                    for line in lines:
                        if line.startswith("STRAVA_REFRESH_TOKEN="):
                            f.write(f"STRAVA_REFRESH_TOKEN={refresh_token}\n")
                            found = True
                        else:
                            f.write(line)
                    if not found:
                        f.write(f"\nSTRAVA_REFRESH_TOKEN={refresh_token}\n")
                env_msg = "\nI have also automatically updated your .env file with the new refresh token!"
        except Exception as e:
            env_msg = f"\nFailed to automatically update .env file: {e}"

        return [TextContent(type="text", text=f"""
✅ Authorization successful!
You have successfully authenticated with Strava.

Your new Refresh Token is: `{refresh_token}`
{env_msg}
""")]
