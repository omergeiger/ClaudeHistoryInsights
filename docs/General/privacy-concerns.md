# Privacy Concerns: Storing Sensitive Personal Data in a Private GitHub Repository

## What "private" on GitHub actually guarantees

A private GitHub repository is an **access control**, not a privacy guarantee.

**What it does guarantee:**
- Other GitHub users cannot browse, search, or clone the repo
- The repo does not appear in public search results or GitHub Explore

That is the full scope of the guarantee.

---

## What it does not guarantee

**GitHub / Microsoft can access it**
GitHub's Terms of Service grant them rights to access private repo content for legal compliance, ToS enforcement, safety investigations, and general business operations (backups, debugging). Microsoft has owned GitHub since 2018 - US law applies.

**Law enforcement access**
Subject to valid legal process: subpoenas, court orders, National Security Letters, FISA requests. GitHub publishes a transparency report with counts, but individual requests are often under gag order.

**GitHub AI features**
If any GitHub Copilot or AI-powered features are enabled on the repo, data sharing terms change. Worth checking what is enabled.

**Account compromise = full exposure**
If GitHub credentials are compromised (phishing, credential stuffing, session hijack), all private repos are immediately accessible. Data is not encrypted with user-controlled keys - it is stored as plaintext on Microsoft's servers.

**Third-party GitHub Apps**
Any OAuth app or GitHub App authorized with `repo` scope can read private repos. Worth auditing connected apps periodically.

**Collaborators**
Anyone granted collaborator access has full read access.

---

## Sensitivity consideration for Claude export data

A Claude data export holds the account identity (name, email, verified phone number if set) plus everything discussed in conversations or saved to Claude Memory. Depending on use, that can include location, family, health, finances, work history, opinions, travel plans, and credentials pasted into a chat. This is usually far more sensitive than typical source code.

A private GitHub repo protects it from **public internet exposure**. It does not protect it from GitHub/Microsoft, US government legal process, or account-level compromise.

---

## Higher-assurance alternatives

| Option | What it adds |
|---|---|
| Local-only (no remote) | No third-party server exposure at all |
| Self-hosted git (Gitea, Forgejo) | You control the server |
| Encrypted before pushing (`git-crypt`, `age`) | Content is ciphertext even if server is accessed |
| Private cloud storage with client-side encryption | Similar posture; no git history |

---

## Choosing the right posture

The right storage choice depends on the actual threat model:

- **General privacy / keeping data off the public internet** - a private GitHub repo is adequate
- **Protection from platform-level access (GitHub/Microsoft)** - requires self-hosting or client-side encryption before push
- **Protection from targeted state-level actors** - local-only or air-gapped storage is the only reliable option

For most personal data management use cases, the main practical risk is account compromise, not GitHub/Microsoft access. Strong authentication (hardware key or passkey, not just TOTP) on the GitHub account is the highest-leverage mitigation.
