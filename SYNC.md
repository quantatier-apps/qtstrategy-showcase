# Workbench Showcase sync

Community owns the public screenshots, version, recorded example and guide destinations. Showcase keeps its bilingual templates, localized copy, styles and interactions in `source/`. The build writes the two pages and their assets to `_site/`. The files at the repository root belong to the previous branch-published site.

Change the layout in `source/page.html` or `source/style.css` and edit translations in `source/copy.json`. If the structure of the Community documents changes, check `get_content` and `read_example` in `source/build_showcase.py` first. Routine content edits do not require workflow changes.

## Local rehearsal

Use Python 3.10 or later with PyYAML, Node 20 or later, and Google Chrome. For another installed Chromium executable, set `CHROME_BIN` to its path. With both checkouts side by side, run these commands in Showcase.

```sh
npm ci --prefix tests --ignore-scripts --no-audit --no-fund
python3 -B tests/simulate_sync.py --community ../community_ubuntu_guide
```

The rehearsal substitutes a local function for the dispatch request, runs the workflow's verification commands on temporary copies and switches a temporary pointer only on success. It needs no GitHub credentials. It does not exercise remote authentication, hosted runners or Pages.

## First activation after release approval

1. **Before pushing any changes to Showcase**, switch its [Pages source](https://github.com/quantatier-apps/qtstrategy-showcase/settings/pages) from branch publishing to **GitHub Actions**. Publishing the repository root would bypass all checks. Keep the repository variable `SHOWCASE_PUBLISH` set to `false`.
2. Add the Showcase workflow and its build inputs on `main`. Run **Sync Workbench Showcase** with publishing disabled. Inspect both pages and the eight files in the resulting Pages artifact. Scope the `github-pages` environment to `main`.
3. In Community, set the Actions secret `SHOWCASE_DISPATCH_TOKEN` to a fine-grained token restricted to `quantatier-apps/qtstrategy-showcase` with [Actions write permission](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event). Keep it out of the repository. Add the Community workflow and run **Notify Workbench Showcase** once. A successful notification means GitHub accepted the request. Check the separate Showcase build and both source revisions in its summary.
4. When authorized to go live, set the Showcase repository variable `SHOWCASE_PUBLISH` to `true` and start a fresh run on `main`. Changing the variable alone does not trigger a run.

## Routine updates

A push to Community's root README or `docs/workbench/**` on `main` requests a rebuild. Showcase design changes also rebuild the site. The U and T links point straight to Discussions, so changing a discussion needs no site build.

Only a successful build can reach the Pages deployment job. Failed checks leave the last deployment in place. Fix the input and push again, or start a fresh **Sync Workbench Showcase** run on `main`. If notification fails, check token access and expiration. To pause future deployments without disabling builds, set `SHOWCASE_PUBLISH` to `false`. A defect found after a successful deployment requires restoring the affected source and building again.

[GitHub Pages workflow reference](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
