# Publishing checklist

Everything here is already in the repo; this is the order to do it in.

## 0. Fill in your details (one command)

Three files contain the placeholders `Wergilius` (your GitHub username or
org) and `victor-smart-kill-local` (the repository name, e.g. `victor-smart-kill-local`). From
the repo root:

    GH_OWNER=your-username
    REPO=victor-smart-kill-local
    grep -rlZ 'Wergilius\|victor-smart-kill-local' . | xargs -0 sed -i \
      -e "s/Wergilius/$GH_OWNER/g" -e "s/victor-smart-kill-local/$REPO/g"

Also edit the copyright name in `LICENSE` if you want your real name there,
and confirm the version in `custom_components/victor_local/manifest.json`
(currently `2026.12.0`).

## 1. Create the GitHub repository

1. New public repo named exactly your `victor-smart-kill-local`.
2. Push this folder as the repo root (so `custom_components/`, `hacs.json`,
   `README.md` etc. sit at the top level — HACS requires that):

       git init
       git add .
       git commit -m "Initial release 2026.12.0"
       git branch -M main
       git remote add origin https://github.com/$GH_OWNER/$REPO.git
       git push -u origin main

3. Repo Settings → add a **description** and **topics** like
   `home-assistant`, `hacs`, `victor`, `smart-kill`, `mousetrap`, `integration`.
4. Check the **Actions** tab: the "Validate" workflow (HACS + hassfest) runs on
   push. Both jobs should pass. Fix anything they flag before releasing.

## 2. Make a release

HACS installs from GitHub releases (tags). Create one that matches the
manifest version:

    git tag 2026.12.0
    git push origin 2026.12.0

Then on GitHub: Releases → Draft a new release → choose tag `2026.12.0` →
Generate release notes → Publish. For every future version, bump
`manifest.json` first, then tag with the same number.

## 3. Install via HACS (custom repository)

This works immediately, no approval needed:

1. HACS → three-dot menu → **Custom repositories**.
2. URL `https://github.com/$GH_OWNER/$REPO`, category **Integration**, Add.
3. Install, restart Home Assistant, add the integration.

Share that custom-repository URL and people can install right away.

## 4. (Optional) Get into the HACS default list

So users find it without adding a custom repository. Requirements and PR
process: https://hacs.xyz/docs/publish/include . In short the repo needs a
description, topics, a release, the brand images (already bundled under
`custom_components/victor_local/brand/`, served locally on HA 2026.3+), and the
validate workflow passing. Then open a PR adding your repo to
`hacs/default`. This is reviewed and can take a while.

## 5. (Optional) Brands repository

Local brand images (the `brand/` folder) are enough on HA 2026.3+. If you also
want the icon on older installs or in the HACS UI that reads the central CDN,
add your domain `victor_local` to https://github.com/home-assistant/brands
under `custom_integrations/victor_local/` with the same `icon.png` /
`icon@2x.png` (and `logo.png` / `logo@2x.png`). Not required for the custom-repo
install.

## Pre-flight checklist

- [ ] Placeholders replaced (`grep -rn Wergilius .` returns nothing).
- [ ] `hacs.json` present at repo root with a `name`.
- [ ] `custom_components/victor_local/manifest.json` has `version`,
      `documentation`, `issue_tracker`, `codeowners`.
- [ ] README renders and the badges point at your repo.
- [ ] No secrets committed: `.gitignore` already excludes
      `victor_findings.json`, `victor_traffic.log`, `*.pem`. Double-check you
      never committed real trap tokens.
- [ ] Validate workflow green on GitHub.
- [ ] A release tag matching the manifest version.
