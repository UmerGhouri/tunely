# Publishing to PyPI

Tunely is published on PyPI (the Python Package Index) as **`tunely-ai`**. The name `tunely` was already
taken by an unrelated project. Only the install name is different: you still `import tunely` and run
`tunely start`. Once it is published, anyone can install it with:

```bash
pip install tunely-ai             # core: engine, server, dashboard
pip install "tunely-ai[rag]"      # + RAG
pip install "tunely-ai[all]"      # everything
```

Publishing is free. It is done by GitHub automatically: when an owner publishes a **release** on GitHub,
the workflow in `.github/workflows/publish.yml` builds the package, checks it and uploads it. No PyPI
password or token is stored anywhere; PyPI trusts this repository's workflow directly
("trusted publishing").

- [First time only: set up PyPI and GitHub](#first-time-only-set-up-pypi-and-github)
- [Every release](#every-release)
- [Add another owner](#add-another-owner)
- [If something goes wrong](#if-something-goes-wrong)

---

## First time only: set up PyPI and GitHub

### 1. Create a PyPI account

1. Register at <https://pypi.org/account/register/> and confirm the email PyPI sends you.
2. Turn on two-factor login (required to publish): **Account settings → Two factor authentication →
   Add 2FA with authentication application**. Scan the QR code with an authenticator app
   (Google Authenticator, Microsoft Authenticator, Authy) and enter the 6-digit code.
3. Save the **recovery codes** PyPI shows you somewhere safe (a password manager). You need them if you
   lose your phone.

### 2. Tell PyPI to trust this repository

1. Open <https://pypi.org/manage/account/publishing/>.
2. Under **Add a new pending publisher**, choose **GitHub** and enter exactly:

    | Field | Value |
    |---|---|
    | PyPI Project Name | `tunely-ai` |
    | Owner | `ayeshashafqat-netizen` |
    | Repository name | `tunely` |
    | Workflow name | `publish.yml` |
    | Environment name | `pypi` |

3. Click **Add**. This also reserves the name `tunely-ai` for you until the first upload.

If the repository moves to another GitHub account or organization, update **Owner** here to match.

### 3. Create the `pypi` environment on GitHub

1. Open the repository on GitHub → **Settings → Environments → New environment**.
2. Name it `pypi` and click **Configure environment**.
3. Recommended: tick **Required reviewers** and add the owners. Every upload then waits until one of
   them clicks **Approve**, so nothing is published by accident.

### 4. Make sure the code is on GitHub

The workflow file `.github/workflows/publish.yml` must be on the `main` branch on GitHub. Check that it is
listed at `https://github.com/ayeshashafqat-netizen/tunely/tree/main/.github/workflows`.

---

## Every release

1. **Choose the new version number.** PyPI never accepts the same version twice, so every release needs
   a new one. Use `MAJOR.MINOR.PATCH`: `0.1.0 → 0.1.1` for fixes, `0.1.0 → 0.2.0` for new features.
2. **Change it in both places** and make sure they match:
    - `pyproject.toml`: `version = "0.1.1"`
    - `src/tunely/__init__.py`: `__version__ = "0.1.1"`
3. **Commit and push** to `main`, and wait for the **ci** check on GitHub to turn green.
4. **Create the release on GitHub:** **Releases → Draft a new release**.
    - **Choose a tag:** type `v0.1.1` (the letter `v` plus the version) and click **Create new tag**.
    - **Title:** `Tunely 0.1.1`.
    - **Description:** what changed (the **Generate release notes** button fills this in).
    - Click **Publish release**.
5. **Approve the upload** (if you turned on required reviewers): open the **Actions** tab → the
   **publish** run → **Review deployments** → **Approve and deploy**.
6. **Check it worked**, a few minutes later:
    - <https://pypi.org/project/tunely-ai/> shows the new version.
    - In a fresh environment: `pip install -U tunely-ai` then `tunely version` prints the new number.

You can also start the workflow by hand from **Actions → publish → Run workflow**, but a release is the
normal way.

---

## Add another owner

Keep at least two owners so nobody is locked out.

- **PyPI:** <https://pypi.org/manage/project/tunely-ai/collaboration/> → invite their PyPI username with
  the role **Owner**. They accept the invitation from their email. (Only possible after the first upload.)
- **GitHub:** repository **Settings → Collaborators → Add people**. Add them to the `pypi` environment's
  required reviewers too.

When someone leaves, remove them in both places.

---

## If something goes wrong

The workflow's log shows the exact error: **Actions** tab → the failed **publish** run → the red step.

| Error | Cause and fix |
|---|---|
| `tag v0.1.1 != version 0.1.0` | The tag and `pyproject.toml` disagree. Fix the version, push, delete the release and its tag on GitHub, and create the release again. |
| `invalid-publisher` / `Trusted publishing exchange failure` | The PyPI publisher settings (step 2) don't match. Check owner, repository, `publish.yml` and environment `pypi` exactly. |
| `File already exists` | That version is already on PyPI. Raise the version number and release again. |
| `The user ... isn't allowed to upload to project` | The name is owned by another account, or your publisher is not set up for `tunely-ai`. |
| The **publish** run waits and does nothing | It is waiting for approval. See step 5 of "Every release". |
| Build step fails | Run the local build below to see the error on your own machine. |

### Build locally (to test, without uploading)

```bash
cd frontend/dashboard && npm ci && npm run build && cd ../..   # the dashboard is bundled into the package
pip install build twine
python -m build                 # writes dist/tunely_ai-<version>-py3-none-any.whl and .tar.gz
twine check --strict dist/*     # the same check PyPI does
```
