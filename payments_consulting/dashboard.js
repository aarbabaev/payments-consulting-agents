const form = document.querySelector("form");
const run = document.querySelector("#run");
const status = document.querySelector("#status");
const trace = document.querySelector("#trace");
const brief = document.querySelector("#brief");
const claims = document.querySelector("#claims");
const market = form.elements.market;
const issuer = form.elements.bank;

function syncIssuers() {
    for (const option of issuer.options) {
        option.hidden = Boolean(option.value) && !option.value.startsWith(market.value + "-");
        option.disabled = option.hidden;
    }
    if (issuer.selectedOptions[0]?.disabled) issuer.value = "";
}

market.addEventListener("change", syncIssuers);
syncIssuers();

function element(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
}

function showBrief(result) {
    claims.replaceChildren();
    if (result.answer_warning) claims.append(element("p", result.answer_warning));
    const sections = {
        answer: "Model synthesis",
        observations: "Observations", hypotheses: "Hypotheses",
        recommendations: "Recommendations", data_requests: "Data requests",
        kpis: "Pilot KPIs", gaps: "Evidence gaps",
    };
    for (const [key, title] of Object.entries(sections)) {
        if (!result[key]?.length) continue;
        const list = document.createElement("ul");
        for (const claim of result[key]) {
            const item = element("li", typeof claim === "string" ? claim : claim.text);
            for (const id of claim.citations ?? []) {
                const link = element("a", id);
                link.href = "#brief-" + encodeURIComponent(id);
                link.addEventListener("click", () => {
                    const source = document.getElementById("brief-" + id);
                    if (source) source.open = true;
                });
                item.append(" ", link);
            }
            list.append(item);
        }
        claims.append(element("h3", title), list);
    }
    if (result.monthly?.length) {
        const heading = element("h3", "Monthly approval rates");
        const table = document.createElement("table");
        const head = table.createTHead().insertRow();
        for (const label of ["Month", "Attempts", "Approvals", "Approval rate"]) {
            const cell = element("th", label);
            cell.scope = "col";
            head.append(cell);
        }
        const body = table.createTBody();
        for (const row of result.monthly) {
            const entry = body.insertRow();
            for (const value of [row.period, row.attempts, row.approvals, row.rate_pct.toFixed(2) + "%"]) {
                entry.append(element("td", value));
            }
        }
        claims.append(heading, table);
    }
    claims.append(element("h3", "Sources"));
    for (const source of result.sources) {
        const details = document.createElement("details");
        details.id = "brief-" + source.id;
        details.append(element("summary", source.title), element("p", source.excerpt));
        claims.append(details);
    }
    brief.hidden = false;
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const mode = event.submitter?.dataset.mode ?? "baseline";
    const query = new URLSearchParams(new FormData(form));
    query.set("mode", mode);
    const buttons = [...form.querySelectorAll("button")];
    for (const button of buttons) button.disabled = true;
    trace.replaceChildren();
    run.hidden = false;
    brief.hidden = true;
    document.querySelector("#baseline").hidden = true;
    status.textContent = mode === "agent" ? "Waiting for the model to select a tool…" : "Running baseline…";
    let finished = false;
    try {
        const response = await fetch("/run?" + query);
        if (!response.ok || !response.body) throw new Error("Run unavailable");
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = "";
        while (true) {
            const {value, done} = await reader.read();
            if (done) break;
            const lines = (buffer + value).split("\n");
            buffer = lines.pop();
            for (const line of lines) {
                const message = JSON.parse(line);
                if (message.kind === "trace") {
                    const event = message.value;
                    const detail = document.createElement("details");
                    detail.append(
                        element("summary", event.id + " · " + event.tool + (event.argument ? " · " + event.argument : "")),
                        element("pre", JSON.stringify(event.result, null, 2)),
                    );
                    trace.append(detail);
                    status.textContent = "Latest tool · " + event.tool;
                } else if (message.kind === "status") {
                    status.textContent = message.value;
                } else if (message.kind === "result") {
                    showBrief(message.value);
                    status.textContent = "Brief verified.";
                    finished = true;
                } else if (message.kind === "error") {
                    status.textContent = message.value;
                    finished = true;
                }
            }
        }
        if (!finished) throw new Error("Incomplete run");
    } catch {
        status.textContent = "The run was interrupted. Try again or run the baseline.";
    } finally {
        for (const button of buttons) button.disabled = false;
    }
});
