# SNUSHA Dashboard UI Refresh

## What changed
- Refreshed the frontend visual system to match the supplied SNUSHA dark glass dashboard reference: deep navy canvas, blue/violet accents, cyan and mint highlights, translucent panels, subtle borders and soft glow.
- Improved sidebar, navigation states, top bar, cards, KPI tiles, filters, tables, badges, charts, pipeline steps, product cards and chat styling.
- Added a short purpose description for each existing dashboard section in the top bar to make the information architecture easier for business users to understand.
- Improved responsive behavior for tablet and mobile widths and added reduced-motion support.

## What did not change
- No backend files, API endpoints, database schema, data files, ML pipeline, forecast formulas, supplier scoring, pricing rules or business calculations were changed.
- Existing frontend component behavior and API calls were retained; this update is a presentation and navigation clarity refresh only.

## Validation
- TypeScript check completed with `tsc --noEmit`.
- Vite production build could not be completed in this Linux environment because the uploaded Windows `node_modules` did not contain Rollup's Linux optional native package. Run `npm install` (or `npm ci`) inside `frontend` on the target machine, then `npm run build`.
