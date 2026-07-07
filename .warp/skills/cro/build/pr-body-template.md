# Experiment PR Body Template

This is the canonical structure for every experiment build PR opened by the
`cro-build` skill. The agent MUST follow this exact section order and include
all human-review sections plus the Sanity-first guardrail evidence. Replace
`{{...}}` placeholders with actual values.

---

## PR body (copy everything below this line into the PR)

```
## Experiment: {{EXPERIMENT_DESC}}

### Hypothesis
{{Full hypothesis text from the Notion entry, including evidence and RICE scores.}}

### Change
- **Control** (`{{PAGE_PATH}}`): {{description of what control shows}}
- **Variant** (`{{VARIANT_PATH}}`): {{description of what variant shows}}
- **Intended Sanity delta paths**:
  - `{{INTENDED_SANITY_PATH_1}}` — {{plain-English description of the intended edit}}
  - `{{INTENDED_SANITY_PATH_2}}` — {{omit if unused}}

### Plan
- **Method**: {{Bayesian (7-day timebox) | Frequentist (fixed sample)}}
- **Primary metric**: `{{PRIMARY_METRIC}}` (baseline CVR: {{BASELINE_CVR}}%)
- **Secondary metric**: `{{SECONDARY_METRIC}}`
- **Split**: 50/50
- **Daily traffic**: ~{{DAILY_PAGEVIEWS}} pageviews/day
- **Ship threshold**: P ≥ 90% + uplift ≥ 5%
- **Kill threshold**: P ≤ 20%
- **Min sample**: 200 visitors/variant before any decision
- **RICE Score**: {{RICE_SCORE}}

### How to verify the changes

1. Check out the branch:
   ```
   git checkout experiment/{{EXPERIMENT_ID}}
   ```
2. Install dependencies and start the dev server:
   ```
   pnpm install && pnpm run dev
   ```
3. Visit the **control** page: http://localhost:3000{{PAGE_PATH}}
4. Visit the **variant** page: http://localhost:3000{{VARIANT_PATH}}
5. **What to look for:** {{One-sentence description of the visible difference between control and variant.}}
6. Confirm the Sanity evidence below shows the variant was cloned and edited in `development`, not generated from markdown.

### How to make further edits

This experiment was built by an Oz agent using the Sanity-first variant workflow. To request changes:

1. Open the original Oz conversation (linked at the bottom of this PR).
2. Describe the exact structured content change you'd like — e.g. "Change `blocks[_key=="hero"].headline` to X".
3. The agent will patch the development Sanity variant, rerun parity with the intended allowlist, mirror the markdown fallback, and push new commits to this PR.

---

### Sanity-first guardrail evidence

#### Sanity clone evidence
- **Command**: `npm run experiment:create-sanity-variant -- --control-route={{PAGE_PATH}} --variant-route={{VARIANT_PATH}} --title="{{VARIANT_TITLE}}" --apply`
- **Dataset written**: `development`
- **Control document**: `{{CONTROL_DOC_ID}}`
- **Variant document**: `{{VARIANT_DOC_ID}}`
- **Dev-sync protection**: {{protected document IDs and expiration, or command output summary}}
- **Result**: {{success output summary}}

#### Intended delta paths
- `{{INTENDED_SANITY_PATH_1}}` — {{expected control value → variant value}}
- `{{INTENDED_SANITY_PATH_2}}` — {{omit if unused}}

#### Control-vs-variant parity/media check
- **Command**: `npm run experiment:variant-parity -- --control-route={{PAGE_PATH}} --variant-route={{VARIANT_PATH}} --allow-path='{{INTENDED_SANITY_PATH_1}}'`
- **Output**:
  ```
  {{PASTE_PARITY_OUTPUT}}
  ```

#### Asset sync and validation
- **Asset sync needed?** {{No — parity reported no missing assets | Yes — missing assets were reported}}
- **Command/output**:
  ```
  {{PASTE_ASSET_SYNC_OUTPUT_OR_NOT_NEEDED}}
  ```
- **Post-sync parity output**:
  ```
  {{PASTE_POST_SYNC_PARITY_OUTPUT_OR_SAME_AS_ABOVE}}
  ```

#### Development Sanity query-back
- **Query**: {{brief description of query; do not paste token values}}
- **Verified fields**:
  - `slug.current`: `{{VARIANT_SLUG}}`
  - `seoNoindex`: `true`
  - `{{INTENDED_SANITY_PATH_1}}`: {{queried value}}
  - **Image references**: {{summary of Sanity image refs / no raw local fallbacks}}

#### Preview readiness
- **Command**: `npm run experiment:preview-check -- --runtime-dataset=development`
- **Output**:
  ```
  {{PASTE_PREVIEW_READINESS_OUTPUT}}
  ```

### Files changed
- `src/content/pages/{{VARIANT_SLUG}}.md` — fallback/versioned artifact mirrored after Sanity query-back (`seoNoindex: true`)
- `src/lib/ab/experiments/{{EXPERIMENT_ID}}.experiment.ts` — experiment config (50/50 split)
- `src/lib/ab/experiments/index.ts` — generated experiment index

### Pre-merge checklist
- [ ] Sanity variant was cloned in `development` with `npm run experiment:create-sanity-variant -- --apply`
- [ ] Only intended structured Sanity paths were patched
- [ ] Parity/media check passed with an explicit allowlist for intended deltas
- [ ] Asset sync was skipped unless parity reported missing assets; if run, post-sync parity passed
- [ ] Development Sanity query-back verified `seoNoindex: true`, intended fields, and image refs
- [ ] `npm run experiment:preview-check -- --runtime-dataset=development` passed
- [ ] Vercel preview renders both `{{PAGE_PATH}}` and `{{VARIANT_PATH}}` with runtime dataset `development`
- [ ] Human reviewer has reviewed the production promotion notes below before merge/launch

### Human production promotion notes
Agents must not write production Sanity or seed production from markdown. Before launch, a human should:
1. Review the intended Sanity delta paths and parity output in this PR.
2. Promote only the approved variant page/content through the human-reviewed production workflow for `your-marketing-site`.
3. Verify production Sanity has `{{VARIANT_SLUG}}` with `seoNoindex: true` and the expected image references.
4. Revalidate affected routes and smoke-test production.
5. Only then mark this PR ready and proceed with merge/launch sequencing. Do not create an active production Sanity experiment before the code deploy/content sequence is approved.

### Marketing guardrail CLI dependency
{{If `npm run experiment:create-sanity-variant` or `npm run experiment:variant-parity` is not available on marketing `main`, state the dependency on the guardrail PR/commit here. Otherwise write `None; guardrail CLI is available on main.`}}

### Links
- 📊 [Dashboard]({{DASHBOARD_URL}})
- 🔗 [Notion hypothesis]({{NOTION_URL}})

---

_Conversation: {{CONVERSATION_URL}}_
_Run: {{RUN_URL}}_

Co-Authored-By: Oz <oz-agent@warp.dev>

_This PR was generated with [Oz](https://warp.dev/oz)._
```
