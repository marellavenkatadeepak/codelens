# Social sign-in

Set the following variables on the backend only. Use separate clients for each deployment.
Leave both keys for an unavailable provider empty. Email login stays available.

| Provider | Server settings | Production redirect URI |
| --- | --- | --- |
| Google | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `https://codelens-rosy.vercel.app/api/auth/google/callback` |
| GitHub | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | `https://codelens-rosy.vercel.app/api/auth/github/callback` |

Use `OAUTH_ORIGIN=https://codelens-rosy.vercel.app` in production. For development set the origin in the backend environment to the local frontend URL. Register matching callback URLs and route /api through the frontend.

The browser obtains enabled providers from `GET /api/auth/providers`. The backend exchanges a code with PKCE, checks the provider identity and verified email, and sets the existing session and CSRF cookies. Access to an existing account requires its linked provider ID or an explicit connection through **Sign-in methods** while signed in. Never add client secrets to frontend variables or source control.

GitHub login requests only profile and email access. Use **Connect repositories** for repository access. Only that flow stores an encrypted GitHub token. Apply Alembic migrations through 0004_oauth_identities when managing migrations separately.
