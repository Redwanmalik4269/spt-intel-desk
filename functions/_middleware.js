// Password gate for the whole site (Cloudflare Pages Function, free plan, no card needed).
//
// The browser shows its standard sign-in box. Any user name works; the password must match
// the SITE_PASSWORD secret set in Cloudflare: Workers & Pages -> spt-intel-desk -> Settings ->
// Variables and Secrets. Change the secret there to change the password, then redeploy.
//
// Fails closed: if SITE_PASSWORD is not set, nobody gets in.
// Note: the GitHub repository is public, so the underlying public data is visible there anyway;
// this gate keeps the dashboard itself to the people you give the password to.

const REALM = "SP&T Intelligence Desk";

function timingSafeEqual(a, b) {
  const enc = new TextEncoder();
  const x = enc.encode(a), y = enc.encode(b);
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i] || 0) ^ (y[i] || 0);
  return diff === 0;
}

function deny(message) {
  return new Response(message, {
    status: 401,
    headers: {
      "WWW-Authenticate": `Basic realm="${REALM}", charset="UTF-8"`,
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

export async function onRequest({ request, env, next }) {
  const expected = env.SITE_PASSWORD;
  if (!expected) {
    return new Response("This site is locked: the SITE_PASSWORD secret has not been set in Cloudflare yet.", {
      status: 503, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
  const auth = request.headers.get("Authorization") || "";
  if (!auth.startsWith("Basic ")) return deny("Sign in with the team password.");
  let decoded = "";
  try { decoded = atob(auth.slice(6)); } catch { return deny("Sign in with the team password."); }
  const password = decoded.slice(decoded.indexOf(":") + 1);
  if (!timingSafeEqual(password, expected)) return deny("Wrong password.");
  const res = await next();
  const out = new Response(res.body, res);
  out.headers.set("Cache-Control", "private, no-store");
  return out;
}
