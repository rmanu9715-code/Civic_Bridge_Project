const API = (window.CIVICBRIDGE_API || "").replace(/\/$/, "");
let token = localStorage.getItem("cb_token") || "";
let me = null;
let authMode = "register";
let currentChallenge = null;

const $ = s => document.querySelector(s);

function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    setTimeout(() => t.classList.remove("show"), 2600);
}

function show(id) {
    $("#" + id).classList.add("show");
}

function hide(id) {
    $("#" + id).classList.remove("show");
}

async function api(path, opts = {}) {
    if (!API || API.includes("YOUR-BACKEND")) {
        throw Error("Set your backend URL in frontend/config.js first.");
    }

    const headers = {
        "Content-Type": "application/json",
        ...(opts.headers || {})
    };

    if (token) headers.Authorization = "Bearer " + token;

    const r = await fetch(API + path, { ...opts, headers });
    const d = await r.json().catch(() => ({
        detail: "Unexpected server response"
    }));

    if (!r.ok) throw Error(d.detail || "Request failed");
    return d;
}

function esc(s = "") {
    return String(s).replace(/[&<>"']/g, c => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    }[c]));
}

function openAuth(mode) {
    authMode = mode;

    $("#authTitle").textContent =
        mode === "register" ? "Join the community" : "Welcome back";

    $("#authSubtitle").textContent =
        mode === "register"
            ? "Create your account and add your voice."
            : "Log in to continue your work.";

    $("#nameField").style.display =
        mode === "register" ? "block" : "none";

    $("#institutionField").style.display =
        mode === "register" ? "block" : "none";

    $("#authSubmit").textContent =
        mode === "register" ? "Create account ↗️" : "Log in ↗️";

    $("#authSwitch").innerHTML =
        mode === "register"
            ? 'Already a member? <a href="#" id="switchAuth">Log in</a>'
            : 'New to CivicBridge? <a href="#" id="switchAuth">Create an account</a>';

    show("authModal");
}

document.addEventListener("click", e => {
    if (e.target.dataset.close) hide(e.target.dataset.close);

    if (e.target.id === "switchAuth") {
        e.preventDefault();
        openAuth(authMode === "register" ? "login" : "register");
    }
});

$("#loginNav").onclick = () => openAuth("login");

$("#joinNav").onclick = () => {
    if (token) openAccount();
    else openAuth("register");
};

// FIX: Logged-in users go directly to the report form.
["heroJoin", "ctaJoin"].forEach(id => {
    $("#" + id).onclick = () => {
        if (token) show("reportModal");
        else openAuth("login");
    };
});

$("#reportTop").onclick = () => {
    if (token) show("reportModal");
    else openAuth("login");
};

$("#authForm").onsubmit = async e => {
    e.preventDefault();

    const f = new FormData(e.target);
    const body = Object.fromEntries(f.entries());

    try {
        const d = await api(
            "/api/auth/" + (authMode === "register" ? "register" : "login"),
            {
                method: "POST",
                body: JSON.stringify(body)
            }
        );

        token = d.token;
        me = d.user;

        localStorage.setItem("cb_token", token);

        hide("authModal");
        $("#joinNav").textContent = "My account ✓";

        toast("Welcome, " + me.name + "!");
        loadChallenges();
        loadStats();

    } catch (err) {
        toast(err.message);
    }
};

async function loadStats() {
    try {
        const a = await api("/api/analytics");

        $("#statChallenges").textContent = a.total_challenges;
        $("#statUsers").textContent = a.total_users;
        $("#statVotes").textContent = a.total_votes;
    } catch {}
}

async function openAccount() {
    if (!me) {
        try {
            me = await api("/api/auth/me");
        } catch {
            token = "";
            localStorage.removeItem("cb_token");
            return openAuth("login");
        }
    }

    $("#accountInfo").innerHTML =
        `<b>${esc(me.name)}</b><br>
        <span>${esc(me.email)}</span><br>
        <span>${esc(me.institution || "Community member")} · ${esc(me.role)}</span>`;

    try {
        const rows = await api("/api/challenges");

        $("#myChallenges").textContent =
            rows.filter(c => c.author_id === me.id).length;

        $("#myVotes").textContent =
            rows.filter(c => c.supported).length;

    } catch {}

    show("accountModal");
}

$("#logoutBtn").onclick = () => {
    token = "";
    me = null;

    localStorage.removeItem("cb_token");

    hide("accountModal");
    $("#joinNav").textContent = "Join the community ↗️";

    toast("You have signed out.");
    loadChallenges();
};

async function loadChallenges() {
    const q = $("#searchInput").value;
    const cat = $("#categoryFilter").value;
    const status = $("#statusFilter").value;

    try {
        const rows = await api(
            "/api/challenges?" +
            new URLSearchParams({ q, category: cat, status })
        );

        const grid = $("#challengeGrid");

        grid.innerHTML = rows.length
            ? rows.map(c => `
                <article class="challenge-card">
                    <div class="card-top">
                        <span class="pill">${esc(c.category)}</span>
                        <span class="status">${esc(c.status)}</span>
                    </div>
                    <h3>${esc(c.title)}</h3>
                    <p>${esc(c.description.slice(0, 135))}${c.description.length > 135 ? "…" : ""}</p>
                    <div class="card-location">
                        ⌖ ${esc(c.location)} · ${esc(c.urgency)} urgency
                    </div>
                    <div class="card-meta">
                        <span>♡ <b>${c.votes}</b> supports</span>
                        <span>▤ <b>${c.comments}</b> comments</span>
                        <a href="#" data-open="${c.id}" style="margin-left:auto;color:#70dfd0">View ↗️</a>
                    </div>
                </article>
            `).join("")
            : `<div class="empty-state">No challenges found yet. Be the first to share one.</div>`;

        grid.querySelectorAll("[data-open]").forEach(a => {
            a.onclick = e => {
                e.preventDefault();
                openDetail(a.dataset.open);
            };
        });

    } catch (err) {
        $("#challengeGrid").innerHTML =
            `<div class="empty-state">${esc(err.message)}</div>`;
    }
}

$("#searchInput").oninput = loadChallenges;
$("#categoryFilter").onchange = loadChallenges;
$("#statusFilter").onchange = loadChallenges;

$("#challengeForm").onsubmit = async e => {
    e.preventDefault();

    const body = Object.fromEntries(
        new FormData(e.target).entries()
    );

    try {
        await api("/api/challenges", {
            method: "POST",
            body: JSON.stringify(body)
        });

        hide("reportModal");
        e.target.reset();
        $("#aiResult").innerHTML = "";

        toast("Challenge published successfully.");

        loadChallenges();
        loadStats();

    } catch (err) {
        toast(err.message);
    }
};

$("#analyzeBtn").onclick = async () => {
    const body = Object.fromEntries(
        new FormData($("#challengeForm")).entries()
    );

    if (!body.title || !body.description || !body.impact || !body.location) {
        toast("Fill in the title, location, description and impact first.");
        return;
    }

    $("#aiResult").textContent = "Analysing your challenge…";

    try {
        const d = await api("/api/ai/analyze", {
            method: "POST",
            body: JSON.stringify(body)
        });

        $("#aiResult").innerHTML = `
            <b>${esc(d.source)} · ${esc(d.category)} · ${esc(d.urgency)} urgency</b>
            <p>${esc(d.summary)}</p>
            <ol>${d.next_steps.map(x => `<li>${esc(x)}</li>`).join("")}</ol>
        `;

    } catch (err) {
        $("#aiResult").textContent = err.message;
    }
};

async function openDetail(id) {
    try {
        const c = await api("/api/challenges/" + id);

        currentChallenge = id;

        $("#detailContent").innerHTML = `
            <div class="eyebrow">${esc(c.category)} · ${esc(c.location)}</div>
            <h2>${esc(c.title)}</h2>
            <p class="muted">Reported by ${esc(c.author)} · ${esc(c.urgency)} urgency · ${esc(c.status)}</p>
            <p style="color:#b8c7d8;line-height:1.8;font-size:13px">${esc(c.description)}</p>
            <p style="color:#91a6bb;font-size:12px">
                <b>People affected & impact:</b> ${esc(c.impact)}
            </p>
            <div class="detail-actions">
                <button class="btn btn-primary" id="voteBtn">
                    ${c.supported ? "♥️ Supported" : "♡ Support this challenge"} · ${c.votes}
                </button>
            </div>
            <h3 style="font:700 15px var(--display)">Community discussion</h3>
            <div id="discussion">
                ${c.discussion.map(x => `
                    <div class="discussion-item">
                        <small>${esc(x.author)} · ${esc(x.kind === "solution" ? "Proposed solution" : "Comment")}</small>
                        ${esc(x.content)}
                    </div>
                `).join("") || '<p class="muted">No contributions yet. Start the conversation.</p>'}
            </div>
            <div class="detail-comment">
                <textarea id="commentText" placeholder="Share a comment or practical solution..."></textarea>
                <select id="commentKind" style="margin-top:8px">
                    <option value="comment">Comment</option>
                    <option value="solution">Proposed solution</option>
                </select>
                <button class="btn btn-primary" id="commentSend" style="margin-top:10px">
                    Add contribution ↗️
                </button>
            </div>
        `;

        show("detailModal");

        $("#voteBtn").onclick = async () => {
            try {
                await api(`/api/challenges/${id}/vote`, { method: "POST" });
                openDetail(id);
                loadChallenges();
                loadStats();
            } catch (e) {
                toast(e.message);
            }
        };

        $("#commentSend").onclick = async () => {
            const content = $("#commentText").value.trim();

            if (!content) return toast("Write a contribution first.");

            try {
                await api(`/api/challenges/${id}/comments`, {
                    method: "POST",
                    body: JSON.stringify({
                        content,
                        kind: $("#commentKind").value
                    })
                });

                openDetail(id);
                loadChallenges();

            } catch (e) {
                toast(e.message);
            }
        };

    } catch (e) {
        toast(e.message);
    }
}

(async () => {
    if (token) {
        try {
            me = await api("/api/auth/me");
            $("#joinNav").textContent = "My account ✓";
        } catch {
            token = "";
            localStorage.removeItem("cb_token");
        }
    }

    loadChallenges();
    loadStats();
})();

