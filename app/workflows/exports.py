"""Only render frozen report fields; no lookups of live offerings or provider configs."""
import re


def label(text):
    return re.sub(r"[^\w .,:/-]", " ", str(text)).strip() or "Step"


def offering(model):
    return f"{model['provider']} / {model['model']} (#{model['id']})" if model else "None"


def mermaid(report):
    lines = ["flowchart LR"]
    draft = report["draft"]
    assignments = report["alternatives"][report["selected"]]["assignments"]
    for n in draft["nodes"]:
        a = assignments[n["key"]]
        title = n["name"] + ": " + (offering(a["primary"]) if a["primary"] else n["kind"])
        if a["fallback"]:
            title += " / fallback: " + offering(a["fallback"])
        lines.append(f'  W_{n["key"]}["{label(title)}"]')
    for e in draft["edges"]:
        route = f'|"{label(e["condition"])} ({e["probability"] if e["probability"] is not None else "unknown"})"|' if e["condition"] else ""
        lines.append(f'  W_{e["source"]} -->{route} W_{e["target"]}')
    return "\n".join(lines)


def markdown(report):
    def show(x):
        return "Unknown" if x is None else str(round(x, 6))

    draft = report["draft"]
    lines = [f"# {label(draft['name'])} · v{report['number']}", label(draft["objective"]),
             report["explanation"], "Selected: " + report["selected"],
             "```mermaid\n" + mermaid(report) + "\n```",
             "## Integration order", " → ".join(report["order"])]
    for family, choice in report["alternatives"].items():
        lines += [f"## {family}", f"Monthly USD: {show(choice['monthly_usd'])}; latency (ms): {show(choice['latency_ms'])}",
                  f"{choice['privacy']}; hardware: {label(', '.join(choice['hardware']) or 'N/A')}",
                  choice["implementation"] + "; " + choice["maintenance"],
                  "Critical path: " + (" → ".join(choice["critical_path"]) or "Unknown"),
                  f"Decision utility: {choice['utility']}"]
        for n in draft["nodes"]:
            a = choice["assignments"][n["key"]]
            m = a["primary"] or {}
            lines.extend([
                f"### {n['key']} · {label(n['name'])} · {n['capability']}",
                label(n["description"]) if n["description"] else n["kind"],
                f"{n['input_schema']} → {n['output_schema']}; timeout {n['timeout_ms']} ms",
                label(offering(m) if m else n["kind"]) + "; alternative: " + label(offering(a["alternative"])),
                label(m.get("explanation", n["kind"])),
                f"Quality ({m.get('quality_metric') or 'unmeasured'}): {show(m.get('quality'))}; uptime %: {show(m.get('uptime_percent'))}; "
                f"monthly USD: {show(a['monthly_usd'])}; latency ms: {show(a['latency_ms'])}",
                f"Fallback: {label(offering(a['fallback']))}; probability: {show(n['fallback_probability'])}. {a['failure']}",
            ])
            if m.get("benchmark"):
                lines.append("Benchmark runs: " + ", ".join(map(str, m["benchmark"]["run_ids"])))
            if n["latency_ms"] is not None:
                lines.append(f"User-supplied duration: {show(n['latency_ms'])} ms.")
            lines.append(f"Estimated visit probability: {show(a['frequency'])}.")
    for heading, values in [("Usage", [f"{k}: {v}" for k, v in draft["usage"].items()]),
                            ("Constraints", [f"{k}: {v}" for k, v in report["constraints"].items() if v != []]),
                            ("Assumptions and limitations", report["assumptions"] + report["warnings"]),
                            ("Validation tests", report["tests"])]:
        lines.append("## " + heading)
        lines.extend("- " + label(v) for v in values)
    return "\n\n".join(lines)
