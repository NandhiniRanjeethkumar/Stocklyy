import React from "react";

/*
  Renders a structured research report (legend + all sections).
  Used by the Report tab and by the saved-report viewer on the Dashboard,
  so both always look the same.
*/

const KIND_LABELS = {
    fact: "FACT",
    calculated: "CALCULATED",
    ai: "AI INTERPRETATION"
};

const kindStyle = (kind) => {
    if (kind === "fact") return styles.kindFact;
    if (kind === "calculated") return styles.kindCalc;
    return styles.kindAi;
};

const KindBadge = ({ kind }) =>
    kind ? (
        <span style={{ ...styles.kindBadge, ...kindStyle(kind) }}>
            {KIND_LABELS[kind]}
        </span>
    ) : null;

const severityStyle = (severity) => {
    if (severity === "High") return styles.sevHigh;
    if (severity === "Medium") return styles.sevMedium;
    return styles.sevLow;
};

const sentimentStyle = (sentiment) => {
    if (sentiment === "Positive") return styles.sevLow;
    if (sentiment === "Negative") return styles.sevHigh;
    return styles.sevNeutral;
};

// Table cells: turn links into anchors and type labels back into badges
const renderCell = (value) => {
    const text = value == null ? "" : String(value);

    if (text.startsWith("http")) {
        return (
            <a
                href={text}
                target="_blank"
                rel="noopener noreferrer"
                style={styles.link}
            >
                {text.length > 45 ? `${text.slice(0, 42)}...` : text}
            </a>
        );
    }

    const kind = Object.keys(KIND_LABELS).find(
        (key) => KIND_LABELS[key] === text
    );

    return kind ? <KindBadge kind={kind} /> : text;
};

const renderBlock = (block, index) => {
    switch (block.type) {
        case "metrics":
            return (
                <div key={index} style={styles.tableWrap}>
                    <table style={styles.table}>
                        <thead>
                            <tr>
                                {["Item", "Value", "Type", "Source / as of"].map((h) => (
                                    <th key={h} style={styles.th}>{h}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {block.rows.map((row, i) => (
                                <tr key={i}>
                                    <td style={styles.td}>{row.label}</td>
                                    <td style={{ ...styles.td, fontWeight: 600 }}>{row.value}</td>
                                    <td style={styles.td}><KindBadge kind={row.kind} /></td>
                                    <td style={{ ...styles.td, color: "#64748b" }}>
                                        {row.source}
                                        {row.as_of && (
                                            <div style={styles.asOf}>as of {row.as_of}</div>
                                        )}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            );

        case "text":
            return (
                <p key={index} style={styles.paragraph}>
                    <KindBadge kind={block.kind} /> {block.text}
                </p>
            );

        case "list":
            return (
                <div key={index} style={styles.listBlock}>
                    {block.title && (
                        <div style={styles.listTitle}>
                            <KindBadge kind={block.kind} /> {block.title}
                        </div>
                    )}
                    <ul style={styles.list}>
                        {block.items.map((item, i) => (
                            <li key={i} style={{ marginBottom: "5px" }}>
                                {!block.title && <KindBadge kind={block.kind} />}{" "}
                                {item}
                            </li>
                        ))}
                    </ul>
                </div>
            );

        case "notice":
            return (
                <div
                    key={index}
                    style={{
                        ...styles.notice,
                        ...(block.level === "info" ? styles.noticeInfo : styles.noticeWarn)
                    }}
                >
                    {block.text}
                </div>
            );

        case "table":
            return (
                <div key={index} style={styles.tableWrap}>
                    {block.title && <div style={styles.listTitle}>{block.title}</div>}
                    <table style={styles.table}>
                        <thead>
                            <tr>
                                {block.columns.map((c) => (
                                    <th key={c} style={styles.th}>{c}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {block.rows.map((row, i) => (
                                <tr key={i}>
                                    {row.map((cell, j) => (
                                        <td key={j} style={styles.td}>
                                            {renderCell(cell)}
                                        </td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            );

        case "news":
            return (
                <div key={index} style={styles.tableWrap}>
                    {block.items.map((item, i) => (
                        <div key={i} style={styles.newsRow}>
                            <span style={{ ...styles.badge, ...sentimentStyle(item.sentiment) }}>
                                {item.sentiment}
                            </span>
                            <div style={{ flex: 1, minWidth: 0 }}>
                                <div style={styles.newsTitle}>
                                    {item.url ? (
                                        <a
                                            href={item.url}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            style={styles.link}
                                        >
                                            {item.title}
                                        </a>
                                    ) : (
                                        item.title
                                    )}
                                </div>
                                <div style={styles.asOf}>
                                    {item.source} | {item.published_at || "Date unavailable"} |
                                    Event: {item.event}
                                    {item.official && " | Official announcement"}
                                    {item.uncertain && " | Unconfirmed"}
                                </div>
                            </div>
                            <KindBadge kind="ai" />
                        </div>
                    ))}
                </div>
            );

        case "conflicts":
            return (
                <div key={index} style={styles.conflictBox}>
                    {block.items.map((c, i) => (
                        <div key={i} style={styles.conflictItem}>
                            <div style={styles.conflictHead}>
                                <strong>{c.agents.join(" vs ")}</strong>
                                <span style={{ ...styles.badge, ...severityStyle(c.severity) }}>
                                    {c.severity}
                                </span>
                            </div>
                            <p style={styles.paragraph}>
                                <KindBadge kind="calculated" /> {c.message}
                            </p>
                            <ul style={styles.list}>
                                {c.details.map((d) => (
                                    <li key={d}>{d}</li>
                                ))}
                            </ul>
                            <p style={styles.paragraph}>
                                <KindBadge kind="ai" /> Why both can be valid: {c.context}
                            </p>
                            <p style={styles.asOf}>{c.resolution}</p>
                        </div>
                    ))}
                </div>
            );

        default:
            return null;
    }
};

const ReportViewer = ({ report }) => (
    <div>
        <div style={styles.legendBox}>
            {report.legend.map((item) => (
                <div key={item.kind} style={styles.legendItem}>
                    <KindBadge kind={item.kind} />
                    <span style={styles.legendText}>{item.meaning}</span>
                </div>
            ))}
        </div>

        {report.sections.map((sec) => (
            <div key={sec.id} style={styles.card}>
                <div style={styles.sectionHead}>
                    <h3 style={styles.sectionTitle}>{sec.title}</h3>
                    {sec.status !== "completed" && (
                        <span style={{ ...styles.badge, ...styles.sevNeutral }}>
                            {sec.status.replace("_", " ")}
                        </span>
                    )}
                </div>
                {sec.blocks.map(renderBlock)}
            </div>
        ))}

        <p style={styles.disclaimer}>{report.disclaimer}</p>
    </div>
);

const styles = {
    card: {
        padding: "20px 22px",
        borderRadius: "14px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
        marginBottom: "14px",
        minWidth: 0
    },
    legendBox: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(280px, 100%), 1fr))",
        gap: "12px",
        padding: "16px 20px",
        borderRadius: "14px",
        backgroundColor: "#ffffff",
        border: "1px solid #e2e8f0",
        marginBottom: "14px"
    },
    legendItem: { display: "flex", flexDirection: "column", gap: "6px", alignItems: "flex-start" },
    legendText: { fontSize: "12px", color: "#475569", lineHeight: "1.5" },
    sectionHead: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", marginBottom: "14px", paddingBottom: "10px", borderBottom: "1px solid #f1f5f9" },
    sectionTitle: { fontSize: "18px", fontWeight: "700", margin: 0 },
    tableWrap: { overflowX: "auto", marginBottom: "14px", WebkitOverflowScrolling: "touch" },
    table: { width: "100%", borderCollapse: "collapse", fontSize: "13px" },
    th: { textAlign: "left", padding: "8px 10px", backgroundColor: "#334155", color: "#ffffff", fontSize: "12px", fontWeight: "600", whiteSpace: "nowrap" },
    td: { padding: "8px 10px", borderBottom: "1px solid #f1f5f9", verticalAlign: "top", color: "#1e293b", lineHeight: "1.45" },
    asOf: { fontSize: "12px", color: "#64748b", marginTop: "2px", lineHeight: "1.5" },
    paragraph: { fontSize: "14px", color: "#334155", lineHeight: "1.6", margin: "6px 0 12px 0" },
    listBlock: { marginBottom: "14px" },
    listTitle: { fontSize: "14px", fontWeight: "700", margin: "4px 0 8px 0", color: "#1e293b" },
    list: { margin: "4px 0 0 0", paddingLeft: "20px", fontSize: "14px", lineHeight: "1.6", color: "#334155" },
    notice: { padding: "10px 14px", borderRadius: "10px", fontSize: "13px", marginBottom: "12px", lineHeight: "1.5" },
    noticeInfo: { backgroundColor: "#eff6ff", border: "1px solid #bfdbfe", color: "#1e40af" },
    noticeWarn: { backgroundColor: "#fffbeb", border: "1px solid #fde68a", color: "#92400e" },
    kindBadge: { display: "inline-block", padding: "2px 8px", borderRadius: "6px", fontSize: "10px", fontWeight: "800", letterSpacing: "0.03em", whiteSpace: "nowrap" },
    kindFact: { backgroundColor: "#dcfce7", color: "#15803d" },
    kindCalc: { backgroundColor: "#ede9fe", color: "#6d28d9" },
    kindAi: { backgroundColor: "#ffedd5", color: "#c2410c" },
    badge: { padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: "700", whiteSpace: "nowrap" },
    sevHigh: { backgroundColor: "#fee2e2", color: "#dc2626" },
    sevMedium: { backgroundColor: "#fef3c7", color: "#b45309" },
    sevLow: { backgroundColor: "#dcfce7", color: "#15803d" },
    sevNeutral: { backgroundColor: "#f1f5f9", color: "#475569" },
    newsRow: { display: "flex", gap: "12px", alignItems: "flex-start", padding: "10px 0", borderBottom: "1px solid #f1f5f9" },
    newsTitle: { fontSize: "14px", fontWeight: "600", color: "#0f172a", overflowWrap: "anywhere" },
    link: { color: "#2563eb", textDecoration: "none", fontWeight: "600", overflowWrap: "anywhere" },
    conflictBox: { padding: "6px 0" },
    conflictItem: { padding: "12px 16px", borderRadius: "10px", backgroundColor: "#fffbeb", border: "1px solid #fde68a", marginBottom: "10px" },
    conflictHead: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", fontSize: "14px" },
    disclaimer: { marginTop: "16px", fontSize: "12px", color: "#94a3b8", lineHeight: "1.6" }
};

export default ReportViewer;