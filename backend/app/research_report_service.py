from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape
import json, re, uuid
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

REPORT_DIR = Path(__file__).resolve().parent.parent / "generated_reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
REGISTRY: dict[str, dict[str, str]] = {}

def jsonable(x):
    if x is None or isinstance(x,(str,int,float,bool)): return x
    if isinstance(x,dict): return {str(k):jsonable(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)): return [jsonable(v) for v in x]
    return str(x)

def collect_sources(outputs):
    found=[]; seen=set()
    def walk(node, agent):
        if isinstance(node,dict):
            url=next((node.get(k) for k in ("url","source_url","link","article_url") if isinstance(node.get(k),str) and node[k].startswith(("http://","https://"))),None)
            title=next((node.get(k) for k in ("title","headline","name") if node.get(k)),url)
            stamp=next((node.get(k) for k in ("published_at","publishedAt","timestamp","date","created_at") if node.get(k)),None)
            if url and url not in seen:
                seen.add(url); found.append({"agent":agent,"title":str(title or url),"url":url,"timestamp":str(stamp) if stamp else None})
            for v in node.values(): walk(v,agent)
        elif isinstance(node,list):
            for v in node: walk(v,agent)
    for name,value in outputs.items(): walk(value,name)
    return found

def build_report(source):
    out=source.get("agent_outputs") or {}
    fundamental=out.get("fundamental_analysis") or {}
    company=fundamental.get("company",{}) if isinstance(fundamental,dict) else {}
    risk=out.get("risk_analysis") or {}
    hist=risk.get("historical_risk_metrics",{}) if isinstance(risk,dict) else {}
    beta=risk.get("beta",{}) if isinstance(risk,dict) else {}
    reliability=risk.get("data_reliability",{}) if isinstance(risk,dict) else {}
    conflicts=risk.get("cross_agent_conflicts",[]) if isinstance(risk,dict) else []
    limitations=[]
    limitations += [{"agent":k,"reason":v} for k,v in (source.get("agent_errors") or {}).items()]
    limitations += [{"category":"risk_data_quality","reason":x.get("message",str(x))} for x in (risk.get("data_quality_issues",[]) if isinstance(risk,dict) else [])]
    limitations += [{"category":"validation","reason":k+": "+str(v.get("status"))} for k,v in (source.get("validation") or {}).items() if not v.get("valid")]
    return {
      "title":f"AI-Powered Research Report - {source.get('ticker','STOCK')}",
      "agent_outputs": jsonable(out),
      "company_overview":{"company_name":source.get("company_name") or company.get("company_name"),"ticker":source.get("ticker"),"market":source.get("market"),"analysis_period":source.get("analysis_period"),"sector":company.get("sector"),"industry":company.get("industry")},
      "factual_data":{"historical_data":out.get("historical_data"),"fundamental_agent_output":fundamental,"news_agent_output":out.get("news_analysis")},
      "calculated_metrics":{"annualized_volatility_percent":hist.get("annualized_volatility"),"maximum_drawdown_percent":hist.get("maximum_drawdown"),"beta":beta.get("value"),"beta_benchmark":beta.get("benchmark"),"data_reliability_percent":reliability.get("score"),"data_reliability_label":reliability.get("label")},
      "ai_generated_interpretations":{"technical_analysis":out.get("technical_analysis"),"risk_assessment":{"overall_risk_assessment":risk.get("overall_risk_assessment"),"summary":risk.get("summary"),"risk_factors":risk.get("risk_factors",risk.get("risk_findings",[]))},"supervisor_conclusion":source.get("conclusion")},
      "conflicting_findings":conflicts,
      "sources":collect_sources(out),"limitations":limitations,
      "validation":source.get("validation",{}),"source_report_status":source.get("status"),
      "generated_at":datetime.now(timezone.utc).isoformat(),
      "disclaimer":"Informational research support only. Not investment advice or a stock-price forecast."
    }

def markdown_report(r):
    sections=[("Company Overview",r["company_overview"]),("Factual Data",r["factual_data"]),("Calculated Metrics",r["calculated_metrics"]),("AI-Generated Interpretations",r["ai_generated_interpretations"]),("Conflicting Findings",r["conflicting_findings"]),("Data Limitations and Uncertainty",r["limitations"]),("Output Validation",r["validation"])]
    lines=["# "+r["title"],"",f"Generated (UTC): {r['generated_at']}","",
    "> Factual data is returned by agents/providers. Calculated metrics are numerical outputs. AI-generated interpretations are model/agent assessments, not verified facts.",""]
    for title,data in sections: lines += ["## "+title,"","```json",json.dumps(jsonable(data),ensure_ascii=False,indent=2),"```",""]
    lines += ["## Supporting Sources and Timestamps",""]
    if r["sources"]:
        lines += [f"- [{s['title']}]({s['url']}) — {s['agent']} — {s['timestamp'] or 'Timestamp not supplied'}" for s in r["sources"]]
    else: lines.append("No source URLs were returned by the agents; no citations or timestamps were invented.")
    lines += ["","## Disclaimer","",r["disclaimer"]]
    return "\n".join(lines)

def create_report_files(source):
    report=build_report(source); rid=uuid.uuid4().hex
    ticker=re.sub(r"[^A-Za-z0-9_-]","",str(report["company_overview"].get("ticker") or "STOCK"))
    stem=f"{ticker}_Research_Report_{rid[:8]}"
    md=REPORT_DIR/f"{stem}.md"; pdf=REPORT_DIR/f"{stem}.pdf"
    md.write_text(markdown_report(report),encoding="utf-8")
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="M8Title",parent=styles["Title"],alignment=TA_CENTER,textColor=colors.HexColor("#294b85")))
    styles.add(ParagraphStyle(name="M8Head",parent=styles["Heading2"],textColor=colors.HexColor("#3157a4"),spaceBefore=10))
    styles.add(ParagraphStyle(name="M8Code",parent=styles["Code"],fontSize=7,leading=9))
    doc=SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=16*mm,leftMargin=16*mm,topMargin=16*mm,bottomMargin=16*mm)
    story=[Paragraph(escape(report["title"]),styles["M8Title"]),Paragraph(escape(report["disclaimer"]),styles["BodyText"]),Spacer(1,10)]
    parts=[("1. Company Overview",report["company_overview"]),("2. Factual Data",report["factual_data"]),("3. Calculated Metrics",report["calculated_metrics"]),("4. AI-Generated Interpretations",report["ai_generated_interpretations"]),("5. Conflicting Findings",report["conflicting_findings"]),("6. Data Limitations and Uncertainty",report["limitations"]),("7. Output Validation",report["validation"]),("8. Supporting Sources and Timestamps",report["sources"])]
    for title,data in parts:
        story.append(Paragraph(escape(title),styles["M8Head"]))
        for line in json.dumps(jsonable(data),ensure_ascii=False,indent=2).splitlines():
            story.append(Paragraph(escape(line) or "&nbsp;",styles["M8Code"]))
    doc.build(story)
    return {"report_id":rid,"report":report,"pdf_path":str(pdf),"markdown_path":str(md),"pdf_filename":pdf.name,"markdown_filename":md.name}

def register_report(rid, owner, pdf, md=None):
    REGISTRY[rid] = {
        "owner": str(owner),
        "pdf": str(pdf) if pdf else "",
        "markdown": str(md) if md else ""
    }
def owned_path(rid,owner,kind):
    item=REGISTRY.get(rid)
    if not item or item["owner"]!=str(owner): return None
    p=Path(item["markdown" if kind=="markdown" else "pdf"])
    return p if p.is_file() else None
