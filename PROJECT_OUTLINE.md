# GitHub PR Auto-Approver — Project Outline

A small backend service. It exposes one endpoint that accepts a GitHub PR link and approves that PR — using whichever of *your* GitHub accounts/tokens you specify in the request.

## Core idea

You maintain several GitHub accounts (or several tokens on one account with different repo access). Each is stored under a short **key name** in a config file. A request specifies the PR link *and* which key to approve with, so one endpoint can approve on behalf of any of your accounts.

## Architecture

1. **Config file** — holds a map of account keys → tokens (and optional metadata like label/owner)
2. **HTTP endpoint** — `POST /approve`
3. **Request body** — PR URL + which account key to use + optional review comment
4. **Service logic** — looks up the token for that key, parses the PR URL, calls GitHub's "create a review" API with `APPROVE`
5. **Response** — success/failure, link to the submitted review

## Config file (shape, not code)

A YAML file, structured as a flat list of accounts. Since this lives in a private repo, it's fine to commit directly — no need to gitignore it:

```
accounts:
  - username: <github username 1>
    pat: <PAT for username 1>
  - username: <github username 2>
    pat: <PAT for username 2>
```

Each entry is just a `username` and its `pat` — nothing else. The request body references a PR approval by `username` directly.

### Updating a PAT
- Generate the new token on GitHub: **Settings → Developer settings → Fine-grained tokens** (or Personal access tokens → Tokens (classic))
- Set the same repo scope and **Pull requests: Read and write** permission as the token it replaces
- Open the YAML config file and replace the `pat` value under that username's entry with the new token
- Delete/revoke the old token from GitHub's token settings page once the new one is confirmed working
- No restart should be needed beyond the service re-reading the config file (on next request, or on redeploy, depending on how the config is loaded)

## Request body (shape, not code)

```
{
  "url": "https://github.com/owner/repo/pull/123",
  "username": "username 2",
  "comment": "LGTM"        (optional)
}
```

- `url` — the PR link
- `username` — which account's PAT to approve with (matched against the config list)
- `comment` — optional text attached to the approval review

## Endpoint behavior

- Validates the request is authenticated (see Security below)
- Looks up `username` in the config list; 404/400 if no matching entry exists
- Parses `owner`, `repo`, `pull_number` out of `url`
- Calls GitHub's review-creation endpoint using that username's PAT, with an APPROVE event
- Returns the result (review ID + URL) or the error GitHub gave back

## What's needed from your end

### 1. One GitHub Personal Access Token per account
- Fine-grained token, scoped to only the repos that account should touch
- Permission: **Pull requests — Read and write**
- One token per entry in the config file

### 2. The config file itself
- Decide account key names (`personal`, `work`, `alt`, etc.)
- Fill in each token + label
- Keep this file out of git (add to `.gitignore`) since it holds live credentials

### 3. A way to authenticate calls to your own endpoint
- A static key: one fixed secret string you generate yourself, sent as a header (e.g. `x-api-key`) on every request
- The endpoint checks the incoming key against this fixed value before doing anything else — reject if it doesn't match
- Since this endpoint can trigger approvals on multiple accounts, it needs this protection so only you can call it; otherwise anyone with the URL could approve arbitrary PRs on your accounts

### 4. Detailed logging
- Every request should be logged: timestamp, PR url, username used, GitHub's response (success or error), and reviewer identity
- This is necessary, not optional — since one endpoint can trigger approvals across multiple accounts, you need a clear audit trail of what was approved, when, and by which account
