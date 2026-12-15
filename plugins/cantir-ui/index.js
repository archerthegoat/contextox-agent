/**
 * Cantir Cordis Host Entry for `dsh --profile web`.
 *
 * Keeps the host side zero-dependency and purely declarative: registering this
 * package via `--patch` causes `dsh-web-app` to include `cantir-ui` in
 * `window.__DSH_BOOT__` and serve `./client.js` at `plugins/??cantir-ui/client.js`.
 */
export const name = "cantir-ui";

export function apply(_ctx) {
  // All UI slot registrations execute in the browser bundle (`./client.js`).
}
