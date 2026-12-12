// Keep warranty information inside the selected browser tab for ten minutes.
const LIFETIME = 10 * 60 * 1000;
const PREFIX = "claimoraTab:";
const APP_ORIGINS = new Set(["http://127.0.0.1:5000", "http://localhost:5000"]);
const FIELDS = ["manufacturer", "product_name", "model_number", "seller", "marketplace", "invoice_number", "order_number", "purchase_date", "warranty_months", "customer_name", "customer_email", "customer_phone"];
const keyFor = tabId => `${PREFIX}${tabId}`;

function targetUrl(input) {
    const url = new URL(input);
    const demo = APP_ORIGINS.has(url.origin) && url.pathname === "/autofill-demo";
    if ((!demo && url.protocol !== "https:") || url.username || url.password)
        throw Error("Only secure manufacturer sites and Claimora's local demo are supported.");
    return url;
}

function safeData(input) {
    if (!input || typeof input !== "object" || Array.isArray(input)) throw Error("Missing warranty details.");
    const data = {};
    for (const field of FIELDS) {
        const value = input[field];
        data[field] = (typeof value === "string" || typeof value === "number") ? String(value).slice(0, 250) : "";
    }
    if (!data.product_name) throw Error("Missing product name.");
    return data;
}

function sameSiteHost(first, next) {
    // www redirects are common, but a different registration portal must be approved.
    const stripWww = host => host.toLowerCase().replace(/^www\./, "");
    return stripWww(first) === stripWww(next);
}

async function getPending(tabId) {
    const key = keyFor(tabId);
    const stored = (await chrome.storage.session.get(key))[key];
    if (!stored) return null;
    if (stored.expires <= Date.now()) {
        await chrome.storage.session.remove(key);
        return null;
    }
    return stored;
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
    (async () => {
        if (message?.type === "OPEN_BRAND_PAGE") {
            const source = new URL(sender.url || "");
            if (!sender.tab || !APP_ORIGINS.has(source.origin) || source.pathname !== "/dashboard" || sender.frameId !== 0)
                throw Error("Start autofill from your Claimora dashboard.");
            const url = targetUrl(message.url);
            const data = safeData(message.data);
            const tab = await chrome.tabs.create({url:"about:blank", active:true});
            if (typeof tab.id !== "number") throw Error("Unable to open a browser tab.");
            try {
                await chrome.storage.session.set({[keyFor(tab.id)]: {
                    data, firstOrigin: url.origin, approvedOrigins: [url.origin], expires: Date.now() + LIFETIME
                }});
                await chrome.tabs.update(tab.id, {url:url.href});
            } catch (error) {
                await chrome.storage.session.remove(keyFor(tab.id));
                await chrome.tabs.remove(tab.id).catch(() => {});
                throw error;
            }
            return {ok:true};
        }

        if (!sender.tab || typeof sender.tab.id !== "number") return null;
        const pending = await getPending(sender.tab.id);
        if (!pending) return null;
        const current = new URL(sender.url || "");
        const first = new URL(pending.firstOrigin);
        const approved = current.protocol === "https:" || APP_ORIGINS.has(current.origin);
        const allowed = approved && (pending.approvedOrigins.includes(current.origin) ||
            (current.protocol === first.protocol && sameSiteHost(first.hostname, current.hostname)));

        if (message?.type === "GET_PENDING_DATA") {
            if (allowed) return {data:pending.data};
            // The panel can show a prompt without exposing any product/customer data.
            if (sender.frameId === 0 && current.protocol === "https:") return {needsApproval:true, hostname:current.hostname};
            return null;
        }
        if (message?.type === "AUTHORIZE_SITE") {
            // Only a top-level HTTPS page can approve its own exact origin.
            if (sender.frameId !== 0 || current.protocol !== "https:") return {ok:false};
            if (!pending.approvedOrigins.includes(current.origin)) {
                pending.approvedOrigins.push(current.origin);
                await chrome.storage.session.set({[keyFor(sender.tab.id)]:pending});
            }
            return {ok:true, data:pending.data};
        }
        if (message?.type === "AUTHORIZE_EMBEDDED_ORIGINS") {
            // Only the active, already approved top-level page can authorize its visible form frames.
            if (sender.frameId !== 0 || !allowed) return {ok:false,error:"Open the authorized manufacturer page first."};
            const frames = await chrome.webNavigation.getAllFrames({tabId:sender.tab.id}) || [];
            const actual = new Set(frames.filter(f => f.frameId !== 0).map(f => {
                try { const u = new URL(f.url); return u.protocol === "https:" ? u.origin : null; }
                catch { return null; }
            }).filter(Boolean));
            const requested = Array.isArray(message.origins) ? message.origins : [];
            const origins = [...new Set(requested)].filter(origin => {
                try { const u = new URL(origin); return u.protocol === "https:" && u.origin === origin && actual.has(origin); }
                catch { return false; }
            });
            if (!origins.length || origins.length > 5) return {ok:false,error:"Registration frame not found. Reload the page and try again."};
            for (const origin of origins) if (!pending.approvedOrigins.includes(origin)) pending.approvedOrigins.push(origin);
            await chrome.storage.session.set({[keyFor(sender.tab.id)]:pending});
            return {ok:true,origins};
        }
        if (message?.type === "CLEAR_PENDING_DATA") {
            if (sender.frameId !== 0) return {ok:false};
            await chrome.storage.session.remove(keyFor(sender.tab.id));
            return {ok:true};
        }
        if (message?.type === "FILL_FRAMES" && sender.frameId === 0 && allowed) {
            // One action also retries compatible forms in same-site iframes.
            await chrome.tabs.sendMessage(sender.tab.id, {type:"RETRY_FILL"}).catch(() => {});
            return {ok:true};
        }
        return null;
    })().then(reply).catch(error => reply({ok:false,error:error.message}));
    return true;
});

chrome.tabs.onRemoved.addListener(id => chrome.storage.session.remove(keyFor(id)).catch(() => {}));
