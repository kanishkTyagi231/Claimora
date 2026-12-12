(() => {
    "use strict";
    const inApp = ["127.0.0.1", "localhost"].includes(location.hostname) && location.port === "5000";

    if (inApp && location.pathname === "/dashboard" && window === window.top) {
        document.addEventListener("click", async event => {
            const link = event.target instanceof Element && event.target.closest("a[data-claimora-autofill]");
            const row = link?.closest("[data-warranty-id]");
            if (!row) return;
            event.preventDefault();
            if (link.dataset.loading) return;
            link.dataset.loading = "1";
            const old = link.textContent;
            link.textContent = "Opening…";
            try {
                const id = Number(row.dataset.warrantyId);
                if (!Number.isSafeInteger(id) || id < 1) throw Error("Invalid warranty record.");
                const response = await fetch(`/api/warranty/${id}`, {credentials:"same-origin",cache:"no-store"});
                if (!response.ok) throw Error("Could not retrieve the warranty. Please log in again.");
                const data = await response.json();
                const result = await chrome.runtime.sendMessage({type:"OPEN_BRAND_PAGE",url:link.href,data});
                if (!result?.ok) throw Error(result?.error || "Extension could not open the page.");
            } catch (error) {
                if (link.dataset.claimoraAutofill === "demo") alert(error.message);
                else if (confirm(`${error.message}\nOpen the manufacturer website without autofill?`)) window.open(link.href,"_blank","noopener");
            } finally {
                link.textContent = old;
                delete link.dataset.loading;
            }
        });
        return;
    }
    if (inApp && location.pathname !== "/autofill-demo") return;

    const LABELS = {
        customer_email:["email address","customer email","your email","email","e mail"],
        customer_phone:["mobile number","phone number","contact number","customer phone","mobile","phone","telephone","contact no"],
        customer_name:["full name","customer name","your name","applicant name","contact name","name"],
        customer_first_name:["first name","firstname","given name"],
        customer_last_name:["last name","lastname","surname","family name"],
        product_name:["product name","product description","product title","item name","product"],
        model_number:["model number","model no","model name","model code","model"],
        invoice_number:["invoice number","invoice no","invoice id","bill number","bill no","invoice"],
        order_number:["order number","order no","order id"],
        purchase_date:["date of purchase","purchase date","date purchased","invoice date","choose invoice date","purchased on","dop"],
        manufacturer:["manufacturer name","manufacturer","brand name","brand"],
        seller:["seller name","retailer name","dealer name","retailer","seller","dealer"],
        marketplace:["marketplace","shopping platform"],
        warranty_months:["warranty months","warranty duration","warranty period"]
    };
    const restricted = /password|otp|one time|verification code|security code|cvv|card number|payment|captcha|search|serial number|imei|pincode|postal code|address/i;
    const clean = input => String(input || "").replace(/([a-z])([A-Z])/g,"$1 $2")
        .replace(/([A-Z]+)([A-Z][a-z])/g,"$1 $2").toLowerCase()
        .replace(/[^a-z0-9]+/g," ").replace(/\s+/g," ").trim();

    function namesFor(field) {
        const labels = [field.name,field.id,field.placeholder,field.getAttribute("aria-label"),field.getAttribute("autocomplete")];
        for (const label of field.labels || []) labels.push(label.textContent);
        for (const id of (field.getAttribute("aria-labelledby") || "").split(/\s+/)) {
            if (id) labels.push(document.getElementById(id)?.textContent);
        }
        // Some brand sites don't use <label> tags but keep them beside the input.
        const parent = field.closest(".form-group,.form-field,.field, .input-group") || field.parentElement;
        if (parent && parent.textContent.length < 140) labels.push(parent.textContent);
        const preceding = field.previousElementSibling;
        if (preceding?.matches("label,span,strong")) labels.push(preceding.textContent);
        return labels.map(clean).filter(Boolean);
    }

    function eligible(field) {
        const type = (field.type || "text").toLowerCase();
        if (field.disabled || field.readOnly || field.hidden || field.closest("[hidden],[aria-hidden='true']")) return false;
        if (!["text","email","tel","date","number","textarea","select-one"].includes(type)) return false;
        const values = namesFor(field);
        if (values.some(x => restricted.test(x))) return false;
        return !String(field.value || "").trim();
    }

    function detect(field,data) {
        const descriptions = namesFor(field);
        let best = {key:null,score:0};
        for (const [key,aliases] of Object.entries(LABELS)) {
            if (!(data[key] || (key.startsWith("customer_") && data.customer_name))) continue;
            const type = (field.type || "text").toLowerCase();
            if (type === "email" && key !== "customer_email") continue;
            if (type === "tel" && key !== "customer_phone") continue;
            if (type === "date" && key !== "purchase_date") continue;
            if (type === "number" && key !== "warranty_months") continue;
            for (const description of descriptions) for (const alias of aliases) {
                // Never interpret an arbitrary product's name field as the customer name.
                const score = description === alias ? 200 + alias.length :
                    alias.length >= 5 && (` ${description} `).includes(` ${alias} `) ? 80 + alias.length : 0;
                if (score > best.score) best = {key,score};
            }
        }
        return best.key;
    }

    function fillField(field,raw,key) {
        let value = String(raw);
        if (key === "purchase_date" && field.type !== "date") {
            const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
            const placeholder = (field.placeholder || "").toLowerCase();
            if (match && (/dd\W*mm\W*yyyy/.test(placeholder) || /invoice date/i.test(namesFor(field).join(" ")))) {
                value = `${match[3]}/${match[2]}/${match[1]}`;
            }
        }
        if (field.type === "date") {
            if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
        }
        if (field.type === "number" && !/^\d+$/.test(value)) return false;
        if (field.tagName === "SELECT") {
            const option = [...field.options].find(opt => clean(opt.value) === clean(value) || clean(opt.textContent) === clean(value));
            if (!option) return false;
            value = option.value;
        }
        try {
            const prototype = field.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype :
                field.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(prototype,"value")?.set;
            if (setter) setter.call(field,value); else field.value = value;
            field.dispatchEvent(new Event("input",{bubbles:true}));
            field.dispatchEvent(new Event("change",{bubbles:true}));
            return true;
        } catch {return false;}
    }

    let warranty = null;
    let panelStatus = null;
    function fill(force) {
        if (!warranty) return 0;
        const matches = [];
        for (const field of document.querySelectorAll("input,textarea,select")) {
            if (!eligible(field)) continue;
            const key = detect(field,warranty);
            if (key) matches.push({field,key});
        }
        const likelyForm = /warranty|register|registration|claim|autofill-demo/i.test(
            `${document.title} ${location.pathname} ${(document.querySelector("h1,h2")?.textContent || "")}`);
        if (!force && (!likelyForm || !matches.some(({key}) => ["product_name","model_number","invoice_number","purchase_date","manufacturer"].includes(key)))) {
            if (panelStatus) panelStatus.textContent = "Open the warranty form, then select Fill matching fields.";
            return 0;
        }
        let count = 0;
        for (const {field,key} of matches) {
            let value = warranty[key];
            if (key === "customer_first_name") value = String(warranty.customer_name || "").trim().split(/\s+/)[0] || "";
            if (key === "customer_last_name") value = String(warranty.customer_name || "").trim().split(/\s+/).slice(1).join(" ");
            if (value && fillField(field,value,key)) count++;
        }
        if (panelStatus) panelStatus.textContent = count
            ? `Filled ${count} field${count === 1 ? "" : "s"}. Please review before submitting.`
            : "No matching empty fields found. Check the registration form.";
        return count;
    }

    chrome.runtime.onMessage.addListener(message => {
        if (message?.type === "RETRY_FILL") {
            // An iframe may only have been approved after it initially loaded.
            chrome.runtime.sendMessage({type:"GET_PENDING_DATA"}).then(pending => {
                if (pending?.data) { warranty = pending.data; fill(true); }
            }).catch(() => {});
        }
    });

    function embeddedOrigins() {
        if (window !== window.top) return [];
        const origins = new Set();
        for (const iframe of document.querySelectorAll("iframe[src]")) {
            try {
                const url = new URL(iframe.src,location.href);
                if (url.protocol === "https:" && url.origin !== location.origin &&
                    (/warranty|register/i.test(`${iframe.src} ${iframe.title}`) ||
                     (location.hostname.endsWith("portronics.com") && url.hostname === "portronics.net"))) origins.add(url.origin);
            } catch { /* Ignore invalid iframe URLs. */ }
        }
        return [...origins];
    }

    function panel(pending) {
        if (window !== window.top || document.getElementById("claimora-autofill-panel")) return;
        const host = document.createElement("div");
        host.id = "claimora-autofill-panel";
        host.style.cssText = "position:fixed;bottom:16px;right:16px;z-index:2147483647";
        const root = host.attachShadow({mode:"closed"});
        root.innerHTML = `<style>
          .panel{font:14px/1.4 Arial,sans-serif;width:270px;max-width:calc(100vw - 32px);box-sizing:border-box;
          background:#fffaf0;color:#531010;border:1px solid #dfbaa0;border-radius:12px;padding:14px;box-shadow:0 8px 26px #0004}
          strong{font-size:15px}p{margin:8px 0 10px}button{font:600 12px Arial,sans-serif;border:1px solid #90231d;
          color:white;background:#90231d;padding:8px 10px;border-radius:7px;cursor:pointer;margin:2px 4px 2px 0}
          .secondary{background:white;color:#90231d}</style>
          <div class="panel"><strong>Claimora Autofill</strong><p id="status"></p>
          <button type="button" id="fill">Fill matching fields</button>
          <button type="button" id="clear" class="secondary">Clear details</button></div>`;
        document.documentElement.appendChild(host);
        panelStatus = root.getElementById("status");
        const fillButton = root.getElementById("fill");
        if (pending.needsApproval) {
            panelStatus.textContent = `This page is on ${pending.hostname}. Allow Claimora to use your warranty details here?`;
            fillButton.textContent = "Allow & fill here";
        }
        fillButton.addEventListener("click", async () => {
            if (!warranty) {
                if (!confirm(`Share selected Claimora warranty details with the form on ${location.hostname}?`)) return;
                const result = await chrome.runtime.sendMessage({type:"AUTHORIZE_SITE"});
                if (!result?.ok || !result.data) { panelStatus.textContent = "Could not authorize this website."; return; }
                warranty = result.data;
                fillButton.textContent = "Fill matching fields";
            }
            const iframeOrigins = embeddedOrigins();
            if (iframeOrigins.length) {
                // Portronics and similar sites render the form on a different domain.
                // Never share warranty data with that domain without user approval.
                const approved = confirm(`This registration form is embedded from ${iframeOrigins.join(", ")}.\nAllow Claimora to fill fields inside that form?`);
                if (approved) {
                    const grant = await chrome.runtime.sendMessage({type:"AUTHORIZE_EMBEDDED_ORIGINS",origins:iframeOrigins}).catch(() => null);
                    if (!grant?.ok) {
                        panelStatus.textContent = grant?.error || "Could not connect to embedded registration form.";
                        return;
                    }
                } else {
                    panelStatus.textContent = "Embedded form access was not approved.";
                    return;
                }
            }
            const count = fill(true);
            await chrome.runtime.sendMessage({type:"FILL_FRAMES"}).catch(() => {});
            if (iframeOrigins.length && !count) panelStatus.textContent = "Autofill requested in embedded form. Check the fields there; invoice upload must be done manually.";
        });
        root.getElementById("clear").addEventListener("click", async () => {
            await chrome.runtime.sendMessage({type:"CLEAR_PENDING_DATA"}).catch(() => {});
            warranty = null;
            host.remove();
        });
        if (warranty) fill(false);
    }

    async function init() {
        const pending = await chrome.runtime.sendMessage({type:"GET_PENDING_DATA"}).catch(() => null);
        if (!pending) return;
        warranty = pending.data || null;
        if (window === window.top) panel(pending);
        if (window !== window.top && warranty) fill(false);
        if (warranty) {
            let scheduled = false;
            const observer = new MutationObserver(() => {
                if (scheduled) return;
                scheduled = true;
                setTimeout(() => {scheduled=false;fill(false);},300);
            });
            observer.observe(document.body || document.documentElement,{subtree:true,childList:true});
            setTimeout(() => observer.disconnect(),30000);
        }
    }
    init();
})();
