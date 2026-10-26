/* Shared WebAuthn helpers -- one cacheable file used by the Security page, the
   second-factor page, and the login page's "Sign in with Face / Fingerprint"
   button. Nothing here ever sees a face or a fingerprint: navigator.credentials
   asks the DEVICE to verify locally and hands back only a signed assertion. */
(function (global) {
    'use strict';

    function getCookie(name) {
        const match = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
        return match ? match.pop() : '';
    }

    function b64urlToBuffer(b64url) {
        const pad = '='.repeat((4 - b64url.length % 4) % 4);
        const b64 = (b64url + pad).replace(/-/g, '+').replace(/_/g, '/');
        const raw = atob(b64);
        const buf = new Uint8Array(raw.length);
        for (let i = 0; i < raw.length; i++) buf[i] = raw.charCodeAt(i);
        return buf.buffer;
    }

    function bufferToB64url(buffer) {
        const bytes = new Uint8Array(buffer);
        let str = '';
        for (let i = 0; i < bytes.length; i++) str += String.fromCharCode(bytes[i]);
        return btoa(str).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    }

    async function postJSON(url, payload) {
        const resp = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCookie('csrftoken') },
            body: JSON.stringify(payload),
        });
        try {
            return await resp.json();
        } catch (e) {
            throw new Error('Unexpected server response (' + resp.status + ')');
        }
    }

    async function getOptions(url) {
        const resp = await fetch(url, { credentials: 'same-origin' });
        let opts;
        try {
            opts = await resp.json();
        } catch (e) {
            throw new Error('Unexpected server response (' + resp.status + ')');
        }
        if (!resp.ok || opts.error) throw new Error(opts.error || ('Server error (' + resp.status + ')'));
        return opts;
    }

    function supported() {
        return !!(global.PublicKeyCredential && navigator.credentials);
    }

    async function platformAvailable() {
        if (!supported() || !global.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable) return false;
        try {
            return await global.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable();
        } catch (e) {
            return false;
        }
    }

    /* kind: 'platform' (this device's face/fingerprint/PIN) or 'security_key' */
    async function register(beginUrl, completeUrl, kind, label) {
        const opts = await getOptions(beginUrl + '?kind=' + encodeURIComponent(kind));
        opts.challenge = b64urlToBuffer(opts.challenge);
        opts.user.id = b64urlToBuffer(opts.user.id);
        (opts.excludeCredentials || []).forEach(function (c) { c.id = b64urlToBuffer(c.id); });

        const cred = await navigator.credentials.create({ publicKey: opts });

        const payload = {
            id: cred.id,
            rawId: bufferToB64url(cred.rawId),
            type: cred.type,
            response: {
                clientDataJSON: bufferToB64url(cred.response.clientDataJSON),
                attestationObject: bufferToB64url(cred.response.attestationObject),
            },
            label: label || '',
        };
        if (cred.response.getTransports) payload.response.transports = cred.response.getTransports();
        return postJSON(completeUrl, payload);
    }

    /* Used for BOTH the second-factor step and passkey sign-in; `extra` is merged
       into the posted body (the passkey button sends { database: '...' }). */
    async function assertWith(beginUrl, completeUrl, extra) {
        const opts = await getOptions(beginUrl);
        opts.challenge = b64urlToBuffer(opts.challenge);
        (opts.allowCredentials || []).forEach(function (c) { c.id = b64urlToBuffer(c.id); });

        const cred = await navigator.credentials.get({ publicKey: opts });

        const payload = Object.assign({
            id: cred.id,
            rawId: bufferToB64url(cred.rawId),
            type: cred.type,
            response: {
                clientDataJSON: bufferToB64url(cred.response.clientDataJSON),
                authenticatorData: bufferToB64url(cred.response.authenticatorData),
                signature: bufferToB64url(cred.response.signature),
                userHandle: cred.response.userHandle ? bufferToB64url(cred.response.userHandle) : null,
            },
        }, extra || {});
        return postJSON(completeUrl, payload);
    }

    /* Turn the browser's terse DOMException names into something a person can act on. */
    function explain(err) {
        const name = err && err.name;
        const here = global.location ? global.location.origin : '';
        if (name === 'NotAllowedError') return 'The device prompt was cancelled, timed out, or not permitted. If you did not cancel it, check that Windows Hello / Face ID / a fingerprint is set up on this device, then try again.';
        if (name === 'SecurityError') return 'The browser blocked this because of the web address (' + here + '). Passkeys only work on http://localhost (not 127.0.0.1 or a network IP) or on HTTPS, and the address must match the server settings.';
        if (name === 'InvalidStateError') return 'This device is already registered for your account.';
        if (name === 'NotSupportedError') return 'This device or browser does not support that kind of sign-in.';
        if (name === 'AbortError') return 'The request was interrupted. Please try again.';
        if (typeof TypeError !== 'undefined' && err instanceof TypeError) return 'Could not reach the server (' + err.message + ').';
        return (err && err.message) ? err.message : 'Something went wrong.';
    }

    global.WebAuthnHelpers = {
        explain: explain,
        supported: supported,
        platformAvailable: platformAvailable,
        register: register,
        assert: assertWith,
        _b64urlToBuffer: b64urlToBuffer,
        _bufferToB64url: bufferToB64url,
    };
})(window);
