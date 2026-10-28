// Hidden login check (keycloak-js "check-sso"): Keycloak redirects this frame back here
// with the result in the address; hand it to the website and nothing else.
window.parent.postMessage(window.location.href, window.location.origin);
