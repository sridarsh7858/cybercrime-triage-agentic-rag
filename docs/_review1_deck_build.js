// Phase 2 Review 1 deck - follows the 12-topic review rubric (Review 1.png)
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const SKILL = "C:/Users/SRIDARSH/.claude/skills/synced/a88c0211-ceff-44de-ad36-d82586b52c6b_f05f9bf0-d359-470e-93aa-48e9a14ee43a/pptx";
const { applyTheme } = require(SKILL + "/scripts/apply_theme.js");

const OUT = process.argv[2] || path.join(__dirname, "Phase2_Review1_v2.pptx");

const THEME = {
  name: "Triage Ink",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B1F2A", lt1: "FFFFFF", dk2: "13294B", lt2: "EEF2F7",
    accent1: "E8871E", accent2: "138A72", accent3: "1C7C99", accent4: "C8433A",
    accent5: "6B5CA5", accent6: "7A8496", hlink: "1C7C99", folHlink: "6B5CA5",
  },
};
const H = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Cybercrime Triage AI - Phase 2 Review 1";
const C = pres.SchemeColor;

// ---------- icons ----------
const ICON_CACHE = {};
async function loadIcon(name, hex) {
  const key = name + hex;
  if (ICON_CACHE[key]) return ICON_CACHE[key];
  let svg = RDS.renderToStaticMarkup(React.createElement(fa[name], { size: 256 }));
  svg = svg.replace(/currentColor/g, "#" + hex);
  if (!svg.includes("xmlns")) svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"');
  const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
  ICON_CACHE[key] = "image/png;base64," + buf.toString("base64");
  return ICON_CACHE[key];
}

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.8, y: 1.3, w: 11.7, h: 0.5, fontSize: 16, bold: true, color: C.accent1, margin: 0, charSpacing: 3 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.85, w: 11.7, h: 1.2, fontSize: 54, bold: true, color: C.background1, margin: 0, valign: "top", align: "left" }, text: "" } },
    { placeholder: { options: { name: "subtitle", type: "body", x: 0.8, y: 3.1, w: 10.5, h: 0.9, fontSize: 20, color: C.background2, margin: 0, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "presenter", type: "body", x: 0.8, y: 5.75, w: 11.7, h: 1.0, fontSize: 15, color: C.background2, margin: 0, valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.32, w: 12.1, h: 0.72, fontSize: 34, bold: true, color: C.text2, margin: 0, valign: "middle", align: "left" }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: 0.6, y: 1.02, w: 12.1, h: 0.45, fontSize: 18, color: C.accent3, margin: 0, valign: "middle" }, text: "" } },
    { text: { text: "Cybercrime Triage AI  |  Phase 2  ·  Review 1", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
  ],
  slideNumber: { x: 12.1, y: 7.02, w: 0.6, h: 0.3, fontSize: 10, color: C.accent6, align: "right", margin: 0 },
});

// ---------- helpers ----------
function content(section, title, sub) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (sub) s.addText(sub, { placeholder: "sub" });
  return s;
}
function box(s, x, y, w, h, fill, opts = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: opts.radius ?? 0.08,
    fill: { color: fill, transparency: opts.transparency ?? 0 },
    line: opts.line ? { color: opts.line, width: opts.lineWidth ?? 1, dashType: opts.dash || "solid" } : { type: "none" },
    objectName: opts.name,
  });
}
function text(s, t, o) {
  s.addText(t, Object.assign({ isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: "top" }, o));
}
async function iconCircle(s, name, x, y, d, circle, iconHex) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: circle }, line: { type: "none" } });
  const pad = d * 0.26;
  s.addImage({ data: await loadIcon(name, iconHex), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad, altText: name });
}
function arrowR(s, x, y, w, color = C.accent6) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width: 1.75, endArrowType: "triangle" } });
}
function arrowD(s, x, y, h, color = C.accent6, arrow = true) {
  s.addShape(pres.shapes.LINE, { x, y, w: 0, h, line: { color, width: 1.75, endArrowType: arrow ? "triangle" : "none" } });
}
function lineH(s, x, y, w, color = C.accent6) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width: 1.75 } });
}
function bullets(items, o = {}) {
  return items.map((t, i) => ({
    text: t,
    options: Object.assign({ bullet: { indent: 16 }, breakLine: i < items.length - 1, paraSpaceAfter: o.space ?? 6 }, o.run || {}),
  }));
}

(async () => {
  // ================= 1. PROJECT OVERVIEW =================
  pres.addSection({ title: "1. Project Overview" });
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "1. Project Overview" });
    s.addText("PHASE 2  |  REVIEW 1", { placeholder: "kicker" });
    s.addText("Cybercrime Triage AI", { placeholder: "title" });
    s.addText("Classifying real cybercrime complaints and giving citizens and cyber cells next steps cited from official sources", { placeholder: "subtitle" });
    s.addText([
      { text: "Presented by: Student name (Register no.)", options: { breakLine: true } },
      { text: "Guide: Guide name, Designation", options: { breakLine: true } },
      { text: "Department / Institution" },
    ], { placeholder: "presenter" });
    // three-step motif
    const steps = [["FaFileAlt", "Complaint"], ["FaBrain", "Model classifies"], ["FaShieldAlt", "Playbooks prescribe"]];
    for (let i = 0; i < 3; i++) {
      const x = 0.8 + i * 2.55;
      await iconCircle(s, steps[i][0], x, 4.25, 0.8, C.accent1, H.dk2);
      text(s, steps[i][1], { x: x + 0.95, y: 4.4, w: 1.5, h: 0.5, fontSize: 14, bold: true, color: C.background1, valign: "middle" });
    }
    s.addNotes("Introduce the project in one line: an AI system that reads a cybercrime complaint, works out the crime type, and gives the victim and the cyber cell officer clear next steps, where every step is cited from an official government source. Fill in your name, register number and guide details on this slide.");
  }
  {
    const s = content("1. Project Overview", "Project Overview", "Problem statement, objectives and scope");
    // Problem
    box(s, 0.6, 1.7, 3.85, 3.95, C.background2, { name: "problem card" });
    await iconCircle(s, "FaExclamationTriangle", 0.85, 1.9, 0.6, C.accent4, H.lt1);
    text(s, "Problem", { x: 1.6, y: 1.95, w: 2.6, h: 0.5, fontSize: 20, bold: true, color: C.text2, valign: "middle" });
    text(s, bullets([
      "Lakhs of complaints reach the National Cybercrime Reporting Portal (NCRP) every year",
      "Victims lose the golden hour, when money can still be frozen, because they don't know whom to contact",
      "Officers read and sort long, messy, often Hinglish complaints by hand",
    ], { space: 8 }), { x: 0.85, y: 2.7, w: 3.4, h: 2.8, fontSize: 14 });
    // Objectives
    box(s, 4.75, 1.7, 3.85, 3.95, C.background2, { name: "objectives card" });
    await iconCircle(s, "FaBullseye", 5.0, 1.9, 0.6, C.accent1, H.lt1);
    text(s, "Objectives", { x: 5.75, y: 1.95, w: 2.6, h: 0.5, fontSize: 20, bold: true, color: C.text2, valign: "middle" });
    const objs = ["Classify the complaint into the official NCRP crime type", "Understand key facts: money lost, when, how contacted, suspect IDs", "Give next steps where every action cites an official source", "Help officers prioritise and link related cases"];
    objs.forEach((o, i) => {
      const y = 2.7 + i * 0.72;
      s.addShape(pres.shapes.OVAL, { x: 5.0, y: y + 0.02, w: 0.36, h: 0.36, fill: { color: C.text2 }, line: { type: "none" } });
      text(s, String(i + 1), { x: 5.0, y: y + 0.02, w: 0.36, h: 0.36, fontSize: 12, bold: true, color: C.background1, align: "center", valign: "middle" });
      text(s, o, { x: 5.5, y, w: 2.95, h: 0.68, fontSize: 14 });
    });
    // Scope
    box(s, 8.9, 1.7, 3.8, 3.95, C.background2, { name: "scope card" });
    await iconCircle(s, "FaThLarge", 9.15, 1.9, 0.6, C.accent3, H.lt1);
    text(s, "Scope", { x: 9.9, y: 1.95, w: 2.6, h: 0.5, fontSize: 20, bold: true, color: C.text2, valign: "middle" });
    text(s, bullets([
      "14 NCRP crime categories, 29 sub-types",
      "English, Hinglish and informal text; typed or screenshot",
      "Two users: citizen and cyber cell officer",
      "Sources: RBI, I4C, CERT-In, NPCI, DoT, SEBI, MeitY (34 official documents)",
    ], { space: 8 }), { x: 9.15, y: 2.7, w: 3.35, h: 2.8, fontSize: 14 });
    // principle
    box(s, 0.6, 5.9, 12.1, 0.85, C.text2, { name: "principle" });
    await iconCircle(s, "FaBalanceScale", 0.85, 6.0, 0.65, C.accent1, H.dk2);
    text(s, [
      { text: "Core principle:  ", options: { bold: true, color: C.accent1 } },
      { text: "The model classifies. The playbooks prescribe.  ", options: { bold: true, color: C.background1 } },
      { text: "The AI never invents an action: every step shown comes from a cited official source.", options: { color: C.background2 } },
    ], { x: 1.7, y: 5.95, w: 10.8, h: 0.75, fontSize: 15, valign: "middle" });
    s.addNotes("Problem: victims lose the golden hour because they don't know whom to contact; officers spend time reading and sorting complaints. Objectives: classify, understand the facts, give cited steps, help officers prioritise. The core principle is the most important idea: the AI only understands and classifies the complaint; the actions come from a verified rulebook of official guidelines.");
  }

  // ================= 2. PHASE 1 OUTCOMES =================
  pres.addSection({ title: "2. Phase 1 Outcomes" });
  {
    const s = content("2. Phase 1 Outcomes", "Phase 1 Outcomes", "Work completed in Semester 7: methodology, architecture and design");
    text(s, "Methodology: agentic RAG pipeline in 7 stages (LangGraph)", { x: 0.6, y: 1.65, w: 12, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
    const st = ["Input\ncleaning", "Intent\nrouting", "Document\nretrieval", "Relevance\ngrading", "Triage\ngeneration", "Self-\ncritique", "Playbook\ngrounding"];
    st.forEach((t, i) => {
      const x = 0.6 + i * 1.75;
      s.addShape(pres.shapes.CHEVRON, { x, y: 2.15, w: 1.8, h: 0.95, fill: { color: i === 6 ? C.accent2 : C.text2 }, line: { type: "none" } });
      text(s, [{ text: String(i + 1), options: { bold: true, breakLine: true, fontSize: 13, color: C.accent1 } }, { text: t, options: { fontSize: 12 } }],
        { x: x + 0.4, y: 2.15, w: 1.05, h: 0.95, color: C.background1, align: "center", valign: "middle" });
    });
    const cards = [
      ["FaProjectDiagram", "Agentic workflow", "LangGraph pipeline that routes, retrieves, generates and critiques its own answer"],
      ["FaDatabase", "Local LLM + vector search", "Llama 3.2 3B (Ollama), nomic embeddings, ChromaDB of past complaints"],
      ["FaImage", "Screenshot reading", "EasyOCR reads scam messages from uploaded screenshots"],
      ["FaDesktop", "Two dashboards", "FastAPI backend; React citizen view and cyber cell officer view"],
    ];
    for (let i = 0; i < 4; i++) {
      const x = 0.6 + i * 3.1;
      box(s, x, 3.4, 2.85, 2.0, C.background2);
      await iconCircle(s, cards[i][0], x + 0.2, 3.58, 0.55, C.accent3, H.lt1);
      text(s, cards[i][1], { x: x + 0.85, y: 3.58, w: 1.9, h: 0.55, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
      text(s, cards[i][2], { x: x + 0.2, y: 4.3, w: 2.5, h: 1.0, fontSize: 13 });
    }
    box(s, 0.6, 5.65, 12.1, 1.1, C.accent1, { transparency: 85 });
    text(s, [
      { text: "What Phase 1 taught us  ", options: { bold: true, color: C.text2, breakLine: true } },
      { text: "A small LLM writing free-text labels was unreliable · vector-only retrieval missed keyword matches · playbook steps were generic and some citations were outdated. Phase 2 fixes each of these.", options: { color: C.text1 } },
    ], { x: 0.85, y: 5.75, w: 11.6, h: 0.9, fontSize: 14, valign: "middle" });
    s.addNotes("Recap of Semester 7: a working agentic RAG prototype with 7 stages. The last stage, playbook grounding, used no AI. We also had OCR and two dashboards. The bottom box is the bridge to Phase 2: three weaknesses we found, which the rest of the talk addresses.");
  }
  {
    const s = content("2. Phase 1 Outcomes", "Phase 1 Outcomes", "What changes from Phase 1 to Phase 2");
    const hdr = { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 14 };
    const rows = [
      ["Area", "Phase 1", "Phase 2"],
      ["Crime types", "Broad categories, free-text label", "14 official NCRP categories, 29 sub-types"],
      ["Classifier", "LLM writes the label", "Fine-tuned HingRoBERTa + vote of similar past cases (RAG fusion)"],
      ["Retrieval", "Vector search only", "Hybrid BM25 + vector (RRF) + re-rank, used in 4 places"],
      ["Knowledge", "Few generic playbook steps", "79 cited steps from 34 sources + 730 passages from 36 official documents"],
      ["Answer", "LLM text + self-critique", "LLM writes only from retrieved passages; code guard drops uncited text"],
      ["User intent", "Greeting or incident", "4 intents: small talk, help, scam check, complaint"],
      ["Privacy", "Basic input cleaning", "Regex identifiers + personal-data masking before the cloud LLM"],
      ["Officer support", "Triage text", "Brief, priority 1–5, similar and linked cases"],
      ["Evaluation", "Small sample", "Leak-free splits, macro-F1, published-benchmark comparison, ablations"],
      ["Deployment", "Laptop", "AWS serverless + Amazon Bedrock (planned)"],
    ];
    const data = rows.map((r, i) => r.map((c, j) => ({
      text: c,
      options: i === 0 ? hdr : { fontSize: 13, color: j === 0 ? C.text2 : C.text1, bold: j === 0, fill: { color: i % 2 ? C.background1 : C.background2 } },
    })));
    s.addTable(data, { x: 0.6, y: 1.65, w: 12.1, colW: [2.1, 3.3, 6.7], rowH: 0.44, border: { type: "solid", pt: 0.5, color: "D5DCE6" }, valign: "middle", margin: [0, 0.1, 0, 0.1] });
    s.addNotes("Summary of Phase 2 in one table. Walk through quickly: official fine-grained categories, a trained classifier helped by retrieval, hybrid search, a real knowledge base of official documents, a guarded generator, a 4-way router, privacy masking, an officer brief, honest evaluation and cloud deployment.");
  }

  // ================= 3. PROJECT REQUIREMENTS =================
  pres.addSection({ title: "3. Project Requirements" });
  {
    const s = content("3. Project Requirements", "Project Requirements", "Finalized functional requirements");
    const fr = [
      ["FaKeyboard", "Accept a complaint as typed text or a screenshot (OCR)"],
      ["FaRoute", "Detect intent: small talk, help question, scam check, complaint"],
      ["FaTags", "Classify into 14 NCRP categories / 29 sub-types, with confidence"],
      ["FaListAlt", "Extract facts and suspect identifiers (phone, UPI, URL, account)"],
      ["FaClock", "Action plan by phase: immediate, within 24 h, follow-up"],
      ["FaQuoteRight", "Official citation on every recommended action"],
      ["FaSearch", "Scam check of a suspicious message; turn it into a complaint if needed"],
      ["FaQuestionCircle", "Answer help questions from official documents"],
      ["FaClipboardCheck", "Officer brief with priority score and similar cases"],
      ["FaLink", "Link complaints that share a phone, UPI ID, URL or account"],
    ];
    for (let i = 0; i < fr.length; i++) {
      const col = i < 5 ? 0 : 1, row = i % 5;
      const x = 0.6 + col * 6.2, y = 1.7 + row * 1.0;
      box(s, x, y, 5.9, 0.85, C.background2);
      await iconCircle(s, fr[i][0], x + 0.15, y + 0.13, 0.6, C.text2, H.lt1);
      text(s, "FR" + (i + 1), { x: x + 0.9, y: y, w: 0.75, h: 0.85, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
      text(s, fr[i][1], { x: x + 1.6, y: y, w: 4.15, h: 0.85, fontSize: 14, valign: "middle" });
    }
    s.addNotes("Ten functional requirements. Stress FR6: every action shown has an official citation. FR7: a citizen can paste a suspicious SMS and get a verdict before any money is lost. FR10: linking complaints that share the same phone number or UPI ID helps the cyber cell spot organised fraud.");
  }
  {
    const s = content("3. Project Requirements", "Project Requirements", "Finalized non-functional requirements");
    const nfr = [
      ["FaCheckDouble", "Trustworthiness", "Zero uncited actions: a code guard removes any sentence without a citation or with an invented number"],
      ["FaLock", "Privacy", "Personal data masked before the cloud LLM; only the cyber cell can see the originals"],
      ["FaLanguage", "Language support", "English, Hinglish and informal text; screenshots through OCR"],
      ["FaRupeeSign", "Cost", "Serverless, pay per request; budget alarms; whole project within a $40 cloud budget"],
      ["FaExpandArrowsAlt", "Scalability", "Stateless API on Lambda + DynamoDB scales with the number of complaints"],
      ["FaFlask", "Reproducibility & quality", "Frozen data splits, tune on validation and score the test set once; 210 automated tests (all pass)"],
    ];
    for (let i = 0; i < 6; i++) {
      const col = i % 3, row = Math.floor(i / 3);
      const x = 0.6 + col * 4.1, y = 1.7 + row * 2.6;
      box(s, x, y, 3.85, 2.35, C.background2);
      await iconCircle(s, nfr[i][0], x + 0.25, y + 0.25, 0.7, C.accent2, H.lt1);
      text(s, nfr[i][1], { x: x + 1.1, y: y + 0.25, w: 2.6, h: 0.7, fontSize: 17, bold: true, color: C.text2, valign: "middle" });
      text(s, nfr[i][2], { x: x + 0.25, y: y + 1.1, w: 3.4, h: 1.15, fontSize: 14 });
    }
    s.addNotes("Non-functional requirements, each with a measurable target. Trustworthiness is the key one: it is enforced by code after the LLM, not by asking the model nicely. Reproducibility matters for the paper: we never tune on the test set.");
  }

  // ================= 4. SYSTEM ARCHITECTURE =================
  pres.addSection({ title: "4. System Architecture" });
  {
    const s = content("4. System Architecture", "System Architecture", "Updated pipeline: one message in, cited triage out (LangGraph)");
    const GREY = C.background2, TEAL = C.accent3, SAF = C.accent1;
    const node = (x, y, w, h, title, desc, kind) => {
      const fill = kind === "llm" ? SAF : kind === "rag" ? TEAL : kind === "dark" ? C.text2 : GREY;
      const tr = kind === "llm" || kind === "rag" ? 82 : 0;
      box(s, x, y, w, h, fill, { transparency: tr, line: kind === "store" ? H.dk2 : undefined, dash: kind === "store" ? "dash" : undefined, radius: 0.06 });
      const col = kind === "dark" ? C.background1 : C.text1;
      text(s, desc ? [{ text: title, options: { bold: true, breakLine: true, fontSize: 13, color: kind === "dark" ? C.background1 : C.text2 } }, { text: desc, options: { fontSize: 11, color: col } }]
        : [{ text: title, options: { bold: true, fontSize: 13, color: col } }],
        { x: x + 0.1, y: y + 0.04, w: w - 0.2, h: h - 0.08, valign: "middle" });
    };
    // top lane
    node(0.6, 1.65, 2.3, 0.8, "Message", "text or screenshot", "dark");
    node(3.3, 1.65, 2.5, 0.8, "Sanitize", "OCR · regex identifiers · PII masking", "code");
    node(6.2, 1.65, 2.3, 0.8, "Intent router", "rules first, LLM fallback", "code");
    arrowR(s, 2.9, 2.05, 0.4); arrowR(s, 5.8, 2.05, 0.4);
    // legend
    const leg = [["code / rules", GREY, 0], ["retrieval (R1–R4)", TEAL, 82], ["LLM step", SAF, 82]];
    leg.forEach((l, i) => {
      const y = 1.62 + i * 0.29;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 9.3, y, w: 0.4, h: 0.22, rectRadius: 0.04, fill: { color: l[1], transparency: l[2] }, line: { color: "B8C1CF", width: 0.5 } });
      text(s, l[0], { x: 9.8, y: y - 0.03, w: 2.8, h: 0.28, fontSize: 11, color: C.text1, valign: "middle" });
    });
    // fan out
    arrowD(s, 7.35, 2.45, 0.3, C.accent6, false);
    lineH(s, 1.975, 2.75, 11.325 - 1.975);
    const bx = [0.6, 3.717, 6.833, 9.95];
    bx.forEach((x) => arrowD(s, x + 1.375, 2.75, 0.25));
    node(bx[0], 3.0, 2.75, 0.85, "Complaint", "full triage below", "dark");
    node(bx[1], 3.0, 2.75, 0.85, "Help question", "R3: RAG over official docs + steps", "rag");
    node(bx[2], 3.0, 2.75, 0.85, "Scam check", "R4: warning signs + 13 scam patterns", "rag");
    node(bx[3], 3.0, 2.75, 0.85, "Small talk", "fixed reply + 1930 reminder", "code");
    // complaint chain
    arrowD(s, 1.975, 3.85, 0.3);
    const chain = [
      ["1 Classify", "HingRoBERTa + R1 vote of similar cases", "rag"],
      ["2 Understand", "facts, summary, search query", "llm"],
      ["3 Retrieve", "R3: BM25 + vector, RRF, rerank", "rag"],
      ["4 Write", "every sentence cites a passage", "llm"],
      ["5 Guard", "drop uncited text, invented numbers", "code"],
      ["6 Officer brief", "priority 1–5, R2 similar + linked", "rag"],
    ];
    chain.forEach((c, i) => {
      const x = 0.6 + i * 2.05;
      node(x, 4.15, 1.85, 1.05, c[0], c[1], c[2]);
      if (i < 5) arrowR(s, x + 1.85, 4.675, 0.2);
    });
    // stores / outputs
    const st = [
      ["Knowledge base", "36 official documents → 730 passages + 79 cited playbook steps", "store"],
      ["Case index", "66,640 past complaints (train split), BM25 + vectors", "store"],
      ["Case store", "live complaints; links by shared phone, UPI, URL, account", "store"],
      ["Outputs", "citizen action plan · cyber cell dashboard", "dark"],
    ];
    st.forEach((c, i) => node(0.6 + i * 3.1, 5.55, 2.8, 1.15, c[0], c[1], c[2]));
    s.addNotes("Walk the diagram top to bottom. Every message is sanitized and routed. Only complaints run the full triage. Classification is done by a fine-tuned model, helped by a vote of similar past complaints (R1). The LLM is used only to understand the complaint and to write the answer, and it can only write from passages retrieved from official documents (R3). A guard written in code checks the answer after the LLM. R2 gives the officer similar and linked cases; R4 powers the scam check. Dashed boxes are the data stores.");
  }
  {
    const s = content("4. System Architecture", "System Architecture", "Cloud deployment on AWS (serverless, planned for Review 2)");
    const flow = [
      ["FaUsers", "Users", "Citizen and cyber cell officer (browser)"],
      ["FaGlobe", "CloudFront + S3", "React web app"],
      ["FaUserShield", "API Gateway + Cognito", "login, citizen / cyber cell roles"],
      ["FaServer", "AWS Lambda", "Docker image: FastAPI + LangGraph + classifier"],
    ];
    for (let i = 0; i < 4; i++) {
      const x = 0.6 + i * 2.35;
      box(s, x, 2.0, 2.0, 1.9, i === 3 ? C.text2 : C.background2);
      await iconCircle(s, flow[i][0], x + 0.65, 2.15, 0.7, i === 3 ? C.accent1 : C.text2, H.lt1);
      text(s, flow[i][1], { x: x + 0.05, y: 2.95, w: 1.9, h: 0.35, fontSize: 14, bold: true, align: "center", color: i === 3 ? C.background1 : C.text2 });
      text(s, flow[i][2], { x: x + 0.05, y: 3.3, w: 1.9, h: 0.55, fontSize: 11, align: "center", color: i === 3 ? C.background2 : C.text1 });
      if (i < 3) arrowR(s, x + 2.0, 2.95, 0.35);
    }
    const stores = [
      ["FaRobot", "Amazon Bedrock", "Nova Micro / Lite for LLM steps; Titan embeddings"],
      ["FaTable", "DynamoDB", "cases, identifiers, PII token maps"],
      ["FaArchive", "Amazon S3", "search indexes, knowledge base, model weights"],
    ];
    lineH(s, 9.65, 2.95, 0.35);
    arrowD(s, 10.0, 2.075, 2.1, C.accent6, false);
    for (let i = 0; i < 3; i++) {
      const y = 1.6 + i * 1.05;
      arrowR(s, 10.0, y + 0.475, 0.25);
      box(s, 10.25, y, 2.45, 0.95, C.accent3, { transparency: 82 });
      text(s, [{ text: stores[i][1], options: { bold: true, breakLine: true, fontSize: 13, color: C.text2 } }, { text: stores[i][2], options: { fontSize: 11 } }],
        { x: 10.37, y: y + 0.03, w: 2.25, h: 0.89, valign: "middle" });
    }
    // bottom cards
    box(s, 0.6, 4.85, 5.9, 1.9, C.accent2, { transparency: 85 });
    text(s, [
      { text: "Today: working end to end on a laptop", options: { bold: true, color: C.text2, breakLine: true, fontSize: 16 } },
      ...bullets(["Ollama Llama 3.2 3B, ChromaDB, FastAPI, React", "Fine-tuned classifier runs on CPU (no GPU in Lambda, so CPU latency is the honest number)"], { space: 4 }),
    ], { x: 0.85, y: 5.0, w: 5.45, h: 1.65, fontSize: 14 });
    box(s, 6.8, 4.85, 5.9, 1.9, C.accent1, { transparency: 85 });
    text(s, [
      { text: "Why serverless + Bedrock", options: { bold: true, color: C.text2, breakLine: true, fontSize: 16 } },
      ...bullets(["Pay per request, nothing running when idle; budget alarms set first", "Bedrock models understand messy Hinglish better than a 3B local model, and scale"], { space: 4 }),
    ], { x: 7.05, y: 5.0, w: 5.45, h: 1.65, fontSize: 14 });
    s.addNotes("Deployment view. The React app is served from S3 through CloudFront. Requests go through API Gateway with Cognito login, so citizens and cyber cell officers see different data. One Lambda function runs the whole pipeline from a Docker image. The LLM steps call Amazon Bedrock; cases go to DynamoDB; indexes and the model live in S3. We avoid OpenSearch Serverless and ECS because of cost. Today everything already runs locally end to end.");
  }

  // ================= 5. MODULE DESCRIPTION =================
  pres.addSection({ title: "5. Module Description" });
  const modules = [
    ["FaUserSecret", "M1  Input & Privacy", "Text or screenshot (EasyOCR). Regex pulls phone, UPI, URL, IFSC, account and amount. Personal data is replaced by tokens before any cloud LLM sees it."],
    ["FaRoute", "M2  Intent Router", "Sorts messages into small talk, help question, scam check or complaint. Rules decide 72% of messages; a constrained LLM call decides the rest."],
    ["FaTags", "M3  Crime Classifier", "Fine-tuned HingRoBERTa with two heads (29 sub-types, 14 categories), fused with a vote of the most similar past complaints (R1)."],
    ["FaListAlt", "M4  Complaint Understanding", "LLM fills a fixed JSON form: money lost, when, contact channel, platforms, actions taken. Grounding checks drop facts the text doesn't support."],
    ["FaBook", "M5  Knowledge Base & Retrieval", "36 official documents split into 730 passages, plus 79 playbook steps. Hybrid BM25 + vector search, RRF fusion, cross-encoder re-rank."],
    ["FaShieldAlt", "M6  Cited Playbooks", "79 steps from 34 official sources. Each step has crime types, conditions on the facts, a phase (immediate / 24 h / follow-up) and an audience."],
    ["FaPenNib", "M7  Triage Writer + Guard", "LLM writes only from retrieved passages; the citation field is limited to retrieved ids. Code drops uncited or invented-number sentences and adds must-show steps (e.g. 1930)."],
    ["FaSearch", "M8  Scam Check", "10 warning-sign rules + 13 known scam patterns give a verdict, cited advice and follow-up questions. If the victim engaged, an LLM drafts a complaint for them to confirm."],
    ["FaClipboardCheck", "M9  Officer Support", "Priority 1–5 with reasons (money lost, golden hour), officer note, top-3 crime types with confidence, similar and linked cases (R2)."],
    ["FaDesktop", "M10  Web App & API", "FastAPI endpoints: analyze, scam convert, cases, linked cases. React dashboards for citizens and cyber cell officers."],
  ];
  for (let part = 0; part < 2; part++) {
    const s = content("5. Module Description", "Module Description", part === 0 ? "Modules M1–M5: from raw message to retrieved evidence" : "Modules M6–M10: from evidence to cited action");
    for (let k = 0; k < 5; k++) {
      const m = modules[part * 5 + k];
      const y = 1.65 + k * 1.03;
      box(s, 0.6, y, 12.1, 0.9, k % 2 ? C.background1 : C.background2, { line: k % 2 ? "D5DCE6" : undefined, lineWidth: 0.75 });
      await iconCircle(s, m[0], 0.78, y + 0.13, 0.64, C.text2, H.lt1);
      text(s, m[1], { x: 1.6, y, w: 3.4, h: 0.9, fontSize: 16, bold: true, color: C.text2, valign: "middle" });
      text(s, m[2], { x: 5.0, y, w: 7.55, h: 0.9, fontSize: 14, valign: "middle" });
    }
    s.addNotes(part === 0
      ? "Modules 1 to 5. M1 masks personal data before anything leaves our system. M2 makes sure only real complaints reach the cyber cell. M3 is the trained classifier; the LLM never picks the label. M4 uses the LLM only to read the complaint into a fixed form, with checks against hallucinated facts. M5 is the search engine over official documents and past cases."
      : "Modules 6 to 10. M6 is the verified rulebook. M7 is where generation happens, but the citation field can only point at retrieved passages, and code checks the answer afterwards. M8 helps a citizen before money is lost. M9 helps the officer decide what to handle first. M10 is the API and the two dashboards.");
  }

  // ================= 6. TECHNOLOGY STACK =================
  pres.addSection({ title: "6. Technology Stack" });
  {
    const s = content("6. Technology Stack", "Technology Stack", "Languages, frameworks, libraries, tools, hardware and software used");
    const tech = [
      ["FaCode", "Languages", "Python 3.12 · JavaScript (React) · JSON for playbooks and schemas"],
      ["FaBrain", "AI / ML", "PyTorch · Hugging Face Transformers · HingRoBERTa · scikit-learn · Llama 3.2 3B (Ollama) · Amazon Bedrock Nova (planned)"],
      ["FaSearch", "Retrieval & RAG", "LangGraph · ChromaDB · bm25s · nomic-embed-text · sentence-transformers cross-encoder"],
      ["FaLayerGroup", "Backend & Frontend", "FastAPI · Uvicorn · Pydantic · React 18 · Vite · Tailwind CSS"],
      ["FaFileAlt", "Data & Documents", "pandas · EasyOCR · PyMuPDF · BeautifulSoup"],
      ["FaCloud", "Cloud (Review 2)", "Lambda · API Gateway · DynamoDB · S3 · CloudFront · Cognito · ECR · Textract"],
      ["FaTools", "Tools", "uv · pytest · Git + GitHub · Docker · VS Code"],
      ["FaMicrochip", "Hardware", "Laptop: RTX 3050 4 GB GPU for fine-tuning; CPU for inference"],
    ];
    for (let i = 0; i < 8; i++) {
      const col = i % 2, row = Math.floor(i / 2);
      const x = 0.6 + col * 6.2, y = 1.65 + row * 1.3;
      box(s, x, y, 5.9, 1.15, C.background2);
      await iconCircle(s, tech[i][0], x + 0.2, y + 0.25, 0.65, col ? C.accent3 : C.text2, H.lt1);
      text(s, tech[i][1], { x: x + 1.05, y: y + 0.1, w: 4.7, h: 0.35, fontSize: 15, bold: true, color: C.text2 });
      text(s, tech[i][2], { x: x + 1.05, y: y + 0.45, w: 4.7, h: 0.65, fontSize: 13 });
    }
    s.addNotes("The stack. Everything is open source except the AWS services. HingRoBERTa is a RoBERTa model pre-trained on Hinglish, which suits NCRP complaints. The GPU is used only to fine-tune; at runtime the model runs on CPU, because Lambda has no GPU.");
  }

  // ================= 7. DATASET =================
  pres.addSection({ title: "7. Dataset / Data Collection" });
  {
    const s = content("7. Dataset / Data Collection", "Dataset / Data Collection", "Real NCRP complaints: IndiaAI CyberGuard AI Hackathon 2024 (I4C, Ministry of Home Affairs)");
    const cats = [
      ["Online Financial Fraud", 59605], ["Online & Social Media Crime", 15519], ["Any Other Cyber Crime", 14000],
      ["Cyber Attack (synthetic)", 4869], ["Sexually Obscene Material", 2279], ["Hacking / Damage to System", 2221],
      ["Sexually Explicit Act", 1908], ["Cryptocurrency Crime", 620], ["Online Gambling / Betting", 561],
      ["CSAM", 449], ["Rape / Gang Rape Content", 316], ["Online Cyber Trafficking", 234],
      ["Cyber Terrorism", 210], ["Ransomware", 74],
    ].reverse();
    s.addChart(pres.charts.BAR, [{ name: "Complaints", labels: cats.map((c) => c[0]), values: cats.map((c) => c[1]) }], {
      x: 0.5, y: 1.6, w: 6.3, h: 5.2, barDir: "bar",
      chartColors: [H.dk2], showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 10, dataLabelColor: H.dk1, dataLabelFormatCode: "#,##0",
      dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt",
      catAxisLabelColor: H.dk1, catAxisLabelFontSize: 11, valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
      showLegend: false, showTitle: true, title: "Complaints per category after cleaning (heavily imbalanced)", titleFontSize: 13, titleColor: H.dk2,
      valAxisMaxVal: 72000,
    });
    // stats
    const stats = [["1,24,915", "raw complaints"], ["97,997", "clean real complaints"], ["57", "median words"]];
    stats.forEach((st, i) => {
      const x = 7.1 + i * 1.9;
      box(s, x, 1.6, 1.75, 1.15, C.background2);
      text(s, st[0], { x, y: 1.66, w: 1.75, h: 0.6, fontSize: 24, bold: true, color: C.accent1, align: "center", valign: "middle" });
      text(s, st[1], { x, y: 2.24, w: 1.75, h: 0.45, fontSize: 12, align: "center", color: C.text1 });
    });
    text(s, "Preprocessing and preparation", { x: 7.1, y: 2.95, w: 5.6, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
    text(s, [
      { text: "Drop empty and under-5-word texts; resolve conflicting labels by majority", options: { bullet: { type: "number" }, breakLine: true, paraSpaceAfter: 4 } },
      { text: "Remove 12,682 duplicates; flag bank boilerplate (7.2%)", options: { bullet: { type: "number" }, breakLine: true, paraSpaceAfter: 4 } },
      { text: "Synthetic LLM-written rows kept out of real-data scores", options: { bullet: { type: "number" }, breakLine: true, paraSpaceAfter: 4 } },
      { text: "Map labels to 29 sub-types; group-aware stratified split, so near-duplicates never cross train / val / test (71,185 / 13,406 / 13,406)", options: { bullet: { type: "number" } } },
    ], { x: 7.1, y: 3.35, w: 5.6, h: 2.0, fontSize: 13 });
    box(s, 7.1, 5.45, 5.6, 1.3, C.accent3, { transparency: 85 });
    text(s, [
      { text: "Two evaluation protocols", options: { bold: true, color: C.text2, breakLine: true } },
      { text: "Strict (ours): leak-free split, 29 sub-types.  Benchmark: the hackathon's own train / test split (85,875 / 29,067, 14 categories), to compare with the published IIT Kanpur result.", options: { fontSize: 13 } },
    ], { x: 7.3, y: 5.53, w: 5.25, h: 1.15, fontSize: 14 });
    s.addNotes("The dataset is real complaints from the National Cybercrime Reporting Portal, released by I4C for the IndiaAI CyberGuard hackathon. It is messy: Hinglish, digits stripped, duplicates, bank boilerplate, and very imbalanced, as the chart shows. We cleaned it and split it so that near-duplicate complaints never appear in both train and test. We report on two protocols: our strict one, and the hackathon's own split so we can compare with the published IIT Kanpur paper (arXiv 2412.16614).");
  }

  // ================= 8. IMPLEMENTATION PROGRESS =================
  pres.addSection({ title: "8. Implementation Progress" });
  {
    const s = content("8. Implementation Progress", "Implementation Progress", "Implementation status of each module");
    const DONE = "Done", PART = "Partly done", NOT = "Review 2";
    const rows = [
      ["Dataset cleaning, labels, leak-free split", DONE, "97,997 real complaints, split frozen"],
      ["Baselines: majority + TF-IDF / LogReg", DONE, "Test macro-F1 0.301"],
      ["M3 Classifier: fine-tuned HingRoBERTa + RAG vote", DONE, "Benchmark accuracy 75.2%"],
      ["M2 Intent router", DONE, "95% accuracy on 100 test messages"],
      ["M4 Fact form + identifier regex", DONE, "Regex precision 100%, recall 95%"],
      ["M5 Hybrid retrieval + knowledge base", DONE, "730 passages; 5 documents need manual download"],
      ["M6 Cited playbooks", DONE, "79 steps, 34 sources, 112 tests"],
      ["M7 RAG triage writer + guard", DONE, "Working; faithfulness evaluation next"],
      ["M8 Scam check + convert to complaint", DONE, "Working; labelled evaluation next"],
      ["M9 Officer brief, priority, linked cases", DONE, "Working"],
      ["M10 FastAPI + React dashboards", DONE, "Runs end to end locally"],
      ["M1 Personal-data masking", PART, "Module built and tested; wiring into the pipeline next"],
      ["AWS deployment, Bedrock, login, database", NOT, "Planned (see work plan)"],
    ];
    const chip = { [DONE]: C.accent2, [PART]: C.accent1, [NOT]: C.accent6 };
    const data = [[
      { text: "Module", options: { bold: true, color: C.background1, fill: { color: C.text2 } } },
      { text: "Status", options: { bold: true, color: C.background1, fill: { color: C.text2 }, align: "center" } },
      { text: "Evidence", options: { bold: true, color: C.background1, fill: { color: C.text2 } } },
    ]].concat(rows.map((r, i) => [
      { text: r[0], options: { color: C.text1, fill: { color: i % 2 ? C.background1 : C.background2 } } },
      { text: r[1], options: { bold: true, color: C.background1, fill: { color: chip[r[1]] }, align: "center" } },
      { text: r[2], options: { color: C.text1, fill: { color: i % 2 ? C.background1 : C.background2 } } },
    ]));
    s.addTable(data, { x: 0.6, y: 1.6, w: 12.1, colW: [5.2, 1.6, 5.3], rowH: 0.37, fontSize: 13, border: { type: "solid", pt: 0.5, color: "D5DCE6" }, valign: "middle", margin: [0, 0.1, 0, 0.1] });
    s.addNotes("Status of every module, each with evidence: a number or a test. Eleven local modules are done and working end to end on the laptop. Personal-data masking is built and tested but not yet wired into the live pipeline. Cloud deployment is the main work before Review 2.");
  }

  // ================= 9. INITIAL RESULTS =================
  pres.addSection({ title: "9. Initial Results" });
  {
    const s = content("9. Initial Results", "Initial Results", "Crime classification: our model beats the published benchmark");
    s.addChart(pres.charts.BAR, [
      { name: "IIT Kanpur (published)", labels: ["Accuracy", "Weighted F1"], values: [74.41, 71.49] },
      { name: "Ours: fine-tuned model", labels: ["Accuracy", "Weighted F1"], values: [74.03, 73.0] },
      { name: "Ours: model + RAG vote", labels: ["Accuracy", "Weighted F1"], values: [75.2, 73.33] },
    ], {
      x: 0.5, y: 1.6, w: 6.6, h: 4.6, barDir: "col", barGapWidthPct: 60,
      chartColors: [H.accent6, H.accent3, H.accent1],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: H.dk1, dataLabelFormatCode: "0.0",
      dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt",
      catAxisLabelColor: H.dk1, catAxisLabelFontSize: 13, valAxisLabelColor: H.accent6, valAxisLabelFontSize: 10,
      valAxisMinVal: 60, valAxisMaxVal: 80, valAxisMajorUnit: 5, valGridLine: { color: "E1E6EE", size: 0.5 }, catGridLine: { style: "none" },
      showLegend: true, legendPos: "b", legendFontSize: 12, legendColor: H.dk1,
      showTitle: true, title: "Benchmark: 14 categories, 29,067 test complaints (axis from 60%)", titleFontSize: 12, titleColor: H.dk2,
    });
    text(s, "Strict protocol (leak-free split, 29 sub-types, test set)", { x: 7.4, y: 1.65, w: 5.3, h: 0.4, fontSize: 15, bold: true, color: C.text2 });
    const rows = [["Model", "Macro-F1", "Accuracy"], ["Majority class", "0.013", "23.7%"], ["TF-IDF + LogReg", "0.301", "46.2%"], ["Fine-tuned HingRoBERTa", "0.310", "50.1%"], ["+ RAG vote (similar cases)", "0.313", "51.6%"]];
    s.addTable(rows.map((r, i) => r.map((c, j) => ({ text: c, options: i === 0 ? { bold: true, color: C.background1, fill: { color: C.text2 }, align: j ? "center" : "left" } : { color: C.text1, bold: i === 4, fill: { color: i === 4 ? "FBE8D2" : i % 2 ? C.background1 : C.background2 }, align: j ? "center" : "left" } }))),
      { x: 7.4, y: 2.1, w: 5.3, colW: [2.9, 1.2, 1.2], rowH: 0.42, fontSize: 14, border: { type: "solid", pt: 0.5, color: "D5DCE6" }, valign: "middle", margin: [0, 0.1, 0, 0.1] });
    box(s, 7.4, 4.45, 5.3, 1.75, C.background2);
    text(s, bullets([
      "Retrieval of similar past cases adds +1.2 accuracy points on top of the fine-tuned model",
      "Strict scores are lower because 29 fine sub-types are harder and nothing leaks",
      "Caveat: 10.8% of benchmark test texts also appear in its train set; we will re-score on non-duplicates",
    ], { space: 5 }), { x: 7.6, y: 4.55, w: 4.95, h: 1.6, fontSize: 13 });
    text(s, "IIT Kanpur: arXiv 2412.16614 (HingRoBERTa, 74.41% accuracy, weighted F1 71.49)", { x: 0.6, y: 6.45, w: 12, h: 0.3, fontSize: 10, color: C.accent6, italic: true });
    s.addNotes("Main classification result. On the hackathon's own split, the same protocol as the published IIT Kanpur paper, our fine-tuned model reaches 74.0% accuracy, and adding a vote of the most similar past complaints (late fusion, kNN style) gives 75.2%, above their 74.41%, with weighted F1 0.733 vs 0.715. Be honest about the caveat: some benchmark test texts are copies of training texts, so retrieval can find them; we will re-score on non-duplicate rows. On our strict leak-free split the same ranking holds. Weights for the fusion were tuned on validation only; the test set was scored once.");
  }
  {
    const s = content("9. Initial Results", "Initial Results", "Why a trained classifier labels the complaint, not the LLM");
    const vals = [["LLM alone (Phase 1 style)", 0.162], ["LLM picks from top-5 shortlist", 0.195], ["LLM + retrieved similar cases", 0.259], ["TF-IDF + LogReg (trained)", 0.329]];
    s.addChart(pres.charts.BAR, [{ name: "Macro-F1", labels: vals.map((v) => v[0]), values: vals.map((v) => v[1]) }], {
      x: 0.5, y: 1.6, w: 6.8, h: 4.2, barDir: "bar",
      chartColors: [H.accent1, H.accent1, H.accent1, H.dk2], barGapWidthPct: 50,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelColor: H.dk1, dataLabelFormatCode: "0.000",
      dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt",
      catAxisLabelColor: H.dk1, catAxisLabelFontSize: 12, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 0.4,
      valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
      showTitle: true, title: "Macro-F1, 29 sub-types, same 627 validation complaints (Llama 3.2 3B)", titleFontSize: 12, titleColor: H.dk2,
    });
    box(s, 0.6, 5.95, 6.6, 0.8, C.accent1, { transparency: 85 });
    text(s, "Retrieval helps the LLM (+6.4 points) but a trained model still wins, so the LLM only reads the complaint and writes the cited answer.", { x: 0.8, y: 5.98, w: 6.25, h: 0.74, fontSize: 13, valign: "middle", color: C.text1 });
    // right: router + retrieval
    box(s, 7.6, 1.6, 5.1, 2.3, C.background2);
    await iconCircle(s, "FaRoute", 7.8, 1.78, 0.55, C.text2, H.lt1);
    text(s, "Intent router (100 messages)", { x: 8.5, y: 1.78, w: 4.1, h: 0.55, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
    [["95%", "accuracy"], ["72%", "decided by rules"], ["0", "complaints lost"]].forEach((st, i) => {
      const x = 7.8 + i * 1.62;
      text(s, st[0], { x, y: 2.5, w: 1.5, h: 0.6, fontSize: 28, bold: true, color: C.accent1, align: "center", valign: "middle" });
      text(s, st[1], { x, y: 3.1, w: 1.5, h: 0.6, fontSize: 12, align: "center" });
    });
    box(s, 7.6, 4.1, 5.1, 2.65, C.background2);
    await iconCircle(s, "FaSearch", 7.8, 4.28, 0.55, C.accent3, H.lt1);
    text(s, "Case retrieval (hit@4, 627 val complaints)", { x: 8.5, y: 4.28, w: 4.1, h: 0.55, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
    const rr = [["BM25 (keywords)", "0.552", "1 ms"], ["Vector (meaning)", "0.561", "38 ms"], ["Hybrid (RRF)", "0.574", "26 ms"], ["Hybrid + re-rank", "0.566", "1977 ms"]];
    s.addTable([[{ text: "Mode", options: { bold: true } }, { text: "hit@4", options: { bold: true, align: "center" } }, { text: "Time / query", options: { bold: true, align: "center" } }]].concat(rr.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: i === 2, align: j ? "center" : "left", color: i === 2 ? C.accent3 : C.text1 } })))),
      { x: 7.8, y: 4.95, w: 4.7, colW: [2.2, 1.0, 1.5], rowH: 0.34, fontSize: 13, border: { type: "none" }, valign: "middle", margin: [0, 0.05, 0, 0.05] });
    s.addNotes("This slide justifies the design. Left: on the same 627 validation complaints, the LLM alone, which is how Phase 1 classified, gets macro-F1 0.162. Giving it a shortlist and the retrieved similar cases lifts it to 0.259, so retrieval clearly helps, but even a simple trained TF-IDF model reaches 0.329, and the fine-tuned model is better still. So the LLM never chooses the label. Right: the router misses no complaint, and hybrid retrieval is the best mode for finding similar cases; the re-ranker is 75 times slower and did not help there.");
  }
  {
    const s = content("9. Initial Results", "Initial Results", "Sample output from the working prototype (real run, laptop)");
    // complaint
    box(s, 0.6, 1.6, 5.0, 2.45, C.text2);
    text(s, "SAMPLE COMPLAINT", { x: 0.85, y: 1.72, w: 4.5, h: 0.3, fontSize: 12, bold: true, color: C.accent1, charSpacing: 2 });
    text(s, "“Yesterday a person called saying he is from SBI customer care and my KYC is pending. He sent a link on WhatsApp, I opened it and entered my card details and OTP. Then Rs 45000 was debited in two transactions. His number is 9876543210. Please help me get my money back.”",
      { x: 0.85, y: 2.05, w: 4.5, h: 1.9, fontSize: 14, italic: true, color: C.background1 });
    // classification
    box(s, 0.6, 4.25, 5.0, 2.5, C.background2);
    text(s, "DETECTED CRIME TYPE (top 3)", { x: 0.85, y: 4.35, w: 4.5, h: 0.3, fontSize: 12, bold: true, color: C.accent3, charSpacing: 2 });
    const top3 = [["Card fraud / SIM swap", 0.624], ["Internet banking fraud", 0.156], ["Vishing (fraud call)", 0.123]];
    top3.forEach((t, i) => {
      const y = 4.75 + i * 0.42;
      text(s, t[0], { x: 0.85, y, w: 2.1, h: 0.34, fontSize: 13, valign: "middle", bold: i === 0 });
      s.addShape(pres.shapes.RECTANGLE, { x: 3.0, y: y + 0.07, w: 1.9, h: 0.2, fill: { color: C.background1 }, line: { type: "none" } });
      s.addShape(pres.shapes.RECTANGLE, { x: 3.0, y: y + 0.07, w: 1.9 * t[1], h: 0.2, fill: { color: i === 0 ? C.accent1 : C.accent6 }, line: { type: "none" } });
      text(s, Math.round(t[1] * 100) + "%", { x: 4.95, y, w: 0.55, h: 0.34, fontSize: 12, valign: "middle", align: "right" });
    });
    text(s, [{ text: "Priority 5 / 5  ", options: { bold: true, color: C.accent4 } }, { text: "money lost · golden hour (yesterday) · suspect phone found", options: { color: C.text1 } }],
      { x: 0.85, y: 6.05, w: 4.6, h: 0.6, fontSize: 13, valign: "middle" });
    // facts
    box(s, 5.85, 1.6, 6.85, 1.4, C.background2);
    text(s, "EXTRACTED FACTS", { x: 6.05, y: 1.7, w: 6.5, h: 0.3, fontSize: 12, bold: true, color: C.accent3, charSpacing: 2 });
    const facts = [["Money lost", "Rs 45,000"], ["When", "today / yesterday"], ["Contact", "phone call"], ["Suspect phone", "9876543210"]];
    facts.forEach((f, i) => {
      const x = 6.05 + i * 1.65;
      text(s, f[0], { x, y: 2.05, w: 1.6, h: 0.3, fontSize: 11, color: C.accent6 });
      text(s, f[1], { x, y: 2.35, w: 1.6, h: 0.45, fontSize: 14, bold: true, color: C.text2 });
    });
    // cited answer
    box(s, 5.85, 3.2, 6.85, 3.55, C.background1, { line: "D5DCE6" });
    text(s, "CITIZEN ACTION PLAN (generated, every sentence cited)", { x: 6.05, y: 3.3, w: 6.5, h: 0.3, fontSize: 12, bold: true, color: C.accent2, charSpacing: 1 });
    const ans = [
      ["Call the 1930 cyber crime helpline now, or report at cybercrime.gov.in.", "I4C · NCRP / 1930"],
      ["Tell your bank at once through its 24x7 fraud channel and ask it to block the card.", "RBI 2017 circular, para 5"],
      ["Report the caller's number on Chakshu (Sanchar Saathi).", "DoT · Sanchar Saathi"],
      ["Keep evidence: screenshots, links, numbers, transaction IDs, dates.", "I4C · NCRP form"],
      ["If the bank doesn't resolve it in 30 days, complain to the RBI Ombudsman.", "RBI · Integrated Ombudsman"],
    ];
    ans.forEach((a, i) => {
      const y = 3.7 + i * 0.6;
      s.addShape(pres.shapes.OVAL, { x: 6.05, y: y + 0.08, w: 0.28, h: 0.28, fill: { color: C.accent2 }, line: { type: "none" } });
      text(s, String(i + 1), { x: 6.05, y: y + 0.08, w: 0.28, h: 0.28, fontSize: 10, bold: true, color: C.background1, align: "center", valign: "middle" });
      text(s, [{ text: a[0] + " ", options: { color: C.text1 } }, { text: "[" + a[1] + "]", options: { color: C.accent3, bold: true, fontSize: 11 } }],
        { x: 6.45, y, w: 6.1, h: 0.56, fontSize: 13, valign: "middle" });
    });
    s.addNotes("A real run of the prototype on a typical vishing complaint. The classifier returns the top three crime types with confidence; the officer sees all three. Regex extracts the amount and the suspect's phone number exactly; the LLM reads when it happened and how the victim was contacted. The priority is 5 because money was lost yesterday, inside the golden hour. On the right is the generated citizen plan: each sentence carries the official source it came from. The full run took about a minute on the laptop CPU; most of that is the local LLM, which is why we move those steps to Bedrock. If time allows, show the live dashboards.");
  }

  // ================= 10. CHALLENGES =================
  pres.addSection({ title: "10. Challenges Faced" });
  {
    const s = content("10. Challenges Faced", "Challenges Faced", "Technical difficulties, limitations and the solutions adopted");
    const rows = [
      ["Real data is noisy and imbalanced (59,605 : 1), with duplicates and boilerplate", "Cleaning, de-duplication, group-aware split, macro-F1 as the main metric"],
      ["Small LLM labels poorly (macro-F1 0.16–0.26)", "Fine-tuned HingRoBERTa + vote of similar cases; the LLM only reads and writes"],
      ["LLM invented labels and facts", "Enum-constrained JSON output (0% invalid labels); grounding checks cut hallucinated 'money lost' from 77% to 15%"],
      ["Risk of uncited or invented actions", "Citation field limited to retrieved ids; code guard; must-show steps re-added"],
      ["Outdated or wrong official citations", "All 34 sources re-verified with a date (e.g. IT Rules 2-hour removal rule, 2025 Digital Lending Directions)"],
      ["Fine-tuning crashed on a 4 GB GPU (system RAM exhausted)", "bf16, frozen embeddings, checkpoints every 2,000 batches, auto-resume watchdog"],
      ["Local LLM is slow (~1 min per complaint on CPU)", "Move LLM steps to Amazon Bedrock; classifier stays on CPU"],
      ["Government sites block automated downloads", "Manual download list; every document keeps its source URL and page"],
    ];
    const data = [[
      { text: "Challenge", options: { bold: true, color: C.background1, fill: { color: C.accent4 } } },
      { text: "Solution adopted", options: { bold: true, color: C.background1, fill: { color: C.accent2 } } },
    ]].concat(rows.map((r, i) => r.map((c) => ({ text: c, options: { color: C.text1, fill: { color: i % 2 ? C.background1 : C.background2 } } }))));
    s.addTable(data, { x: 0.6, y: 1.6, w: 12.1, colW: [5.3, 6.8], rowH: 0.58, fontSize: 13, border: { type: "solid", pt: 0.5, color: "D5DCE6" }, valign: "middle", margin: [0, 0.12, 0, 0.12] });
    s.addNotes("The main challenges and what we did about each. The first three are about trust in the model's output; the fourth and fifth are about trust in the advice; the last three are engineering limits. Mention that every fix is backed by a measurement, e.g. hallucinated 'money lost' facts fell from 77% to 15% after the grounding checks.");
  }

  // ================= 11. WORK COMPLETED VS PLANNED =================
  pres.addSection({ title: "11. Work Completed vs Planned" });
  {
    const s = content("11. Work Completed vs Planned", "Work Completed vs Planned", "Comparison of the planned work and actual implementation progress");
    // stat
    box(s, 0.6, 1.65, 3.2, 5.1, C.text2);
    text(s, "10 / 12", { x: 0.6, y: 2.3, w: 3.2, h: 1.2, fontSize: 60, bold: true, color: C.accent1, align: "center", valign: "middle" });
    text(s, "planned local modules complete", { x: 0.8, y: 3.5, w: 2.8, h: 0.8, fontSize: 16, color: C.background1, align: "center" });
    text(s, "+ 5 items done beyond the plan", { x: 0.8, y: 4.7, w: 2.8, h: 0.8, fontSize: 16, bold: true, color: C.background2, align: "center" });
    const cols = [
      ["FaCheckCircle", "Planned and done", C.accent2, ["Data cleaning + leak-free split", "Baselines", "Constrained labels + fact form", "Cited playbook upgrade", "Hybrid retrieval", "Intent router", "LangGraph pipeline rebuild", "Officer brief + priority", "Automated tests (210 pass)", "Local evaluation vs baseline"]],
      ["FaPlusCircle", "Done beyond plan", C.accent1, ["Fine-tuned HingRoBERTa classifier", "RAG fusion (model + similar cases)", "Benchmark replication vs IIT Kanpur", "Knowledge base + guarded RAG writer", "Scam check → complaint; linked cases"]],
      ["FaHourglassHalf", "Planned, not yet done", C.accent6, ["Privacy masking: wire into pipeline", "End-to-end check of all 29 sub-types", "AWS deployment (Review 2 plan)"]],
    ];
    for (let i = 0; i < 3; i++) {
      const x = 4.1 + i * 2.9;
      box(s, x, 1.65, 2.7, 5.1, C.background2);
      await iconCircle(s, cols[i][0], x + 0.18, 1.8, 0.55, cols[i][2], H.lt1);
      text(s, cols[i][1], { x: x + 0.82, y: 1.8, w: 1.8, h: 0.55, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
      text(s, bullets(cols[i][3], { space: 4 }), { x: x + 0.15, y: 2.55, w: 2.45, h: 4.1, fontSize: 13 });
    }
    s.addNotes("Against the Review 1 plan, 10 of 12 local items are complete. We also did five things that were not in the original plan, most importantly the fine-tuned classifier that beats the published benchmark and the guarded RAG writer over official documents. Still open: wiring privacy masking into the live pipeline and the end-to-end check of all 29 sub-types. Cloud deployment was always planned for after Review 1.");
  }

  // ================= 12. WORK PLAN =================
  pres.addSection({ title: "12. Work Plan for Next Review" });
  {
    const s = content("12. Work Plan for Next Review", "Work Plan for Next Review", "Activities planned before Review 2, with a tentative timeline");
    const plan = [
      ["Week 1", "Finish & measure", "Wire privacy masking; evaluate the RAG writer (faithfulness, citation accuracy, 1930 recall); re-score benchmark on non-duplicates"],
      ["Week 2", "Cloud LLM", "Budget alarms; switch LLM steps to Bedrock Nova; Titan embeddings, re-measure retrieval"],
      ["Week 3", "Deploy", "Docker → ECR → Lambda + API Gateway; React app on S3 + CloudFront"],
      ["Week 4", "Users & data", "DynamoDB case store, Cognito roles (citizen / cyber cell), Textract for screenshots"],
      ["Week 5", "Analytics & ablations", "Analytics + linked-case graph; ablations: no RAG, BM25 vs vector vs hybrid vs re-rank; cost per case"],
      ["Week 6", "Final check", "All 29 sub-types show crime type + cited steps; error analysis; paper and demo"],
    ];
    lineH(s, 0.9, 2.35, 11.5, C.accent6);
    plan.forEach((p, i) => {
      const x = 0.6 + i * 2.05;
      s.addShape(pres.shapes.OVAL, { x: x + 0.12, y: 2.17, w: 0.36, h: 0.36, fill: { color: i === 0 ? C.accent1 : C.text2 }, line: { color: C.background1, width: 2 } });
      text(s, p[0], { x, y: 1.65, w: 1.9, h: 0.4, fontSize: 15, bold: true, color: i === 0 ? C.accent1 : C.text2 });
      box(s, x, 2.8, 1.9, 3.4, C.background2);
      text(s, p[1], { x: x + 0.12, y: 2.9, w: 1.68, h: 0.65, fontSize: 15, bold: true, color: C.text2 });
      text(s, p[2], { x: x + 0.12, y: 3.55, w: 1.68, h: 2.55, fontSize: 14 });
    });
    s.addNotes("Plan until Review 2 (adjust the week numbers to the Review 2 date). Week 1 finishes and measures what is built locally. Weeks 2 to 4 move the system to AWS: Bedrock for the LLM steps, Lambda for the API, DynamoDB for cases, Cognito for login. Week 5 is analytics and the ablation study for the paper. Week 6 is the final end-to-end check: one complaint for each of the 29 sub-types, confirming the crime type and that every step shown carries an official citation.");
  }

  // ================= THANK YOU =================
  {
    const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "12. Work Plan for Next Review" });
    s.addText("THANK YOU", { placeholder: "kicker" });
    s.addText("Questions and feedback", { placeholder: "title" });
    s.addText("“The model classifies. The playbooks prescribe.”", { placeholder: "subtitle" });
    const steps = [["FaFileAlt", "Complaint"], ["FaBrain", "Model classifies"], ["FaShieldAlt", "Playbooks prescribe"]];
    for (let i = 0; i < 3; i++) {
      const x = 0.8 + i * 2.55;
      await iconCircle(s, steps[i][0], x, 4.25, 0.8, C.accent1, H.dk2);
      text(s, steps[i][1], { x: x + 0.95, y: 4.4, w: 1.5, h: 0.5, fontSize: 14, bold: true, color: C.background1, valign: "middle" });
    }
    s.addNotes("Close by repeating the core principle and invite questions.");
  }

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
