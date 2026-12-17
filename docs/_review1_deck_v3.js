// Phase 2 Review 1 deck (v3): plain, simple style. Follows the 12-topic rubric (Review 1.png).
// Build: node docs/_review1_deck_v3.js   ->  docs/Phase2_Review1_v3.pptx
const path = require("path");
const pptxgen = require("pptxgenjs");
const SKILL = "C:/Users/SRIDARSH/.claude/skills/synced/a88c0211-ceff-44de-ad36-d82586b52c6b_f05f9bf0-d359-470e-93aa-48e9a14ee43a/pptx";
const { applyTheme } = require(SKILL + "/scripts/apply_theme.js");

const OUT = process.argv[2] || path.join(__dirname, "Phase2_Review1_v3.pptx");

const THEME = {
  name: "Simple",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: "202124", lt1: "FFFFFF", dk2: "3C4043", lt2: "F1F3F4",
    accent1: "0B6E79", accent2: "188038", accent3: "B06000", accent4: "C5221F",
    accent5: "5F6368", accent6: "DADCE0", hlink: "0B6E79", folHlink: "5F6368",
  },
};
const K = THEME.colors;            // hex values, for the few hex-only options
const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";       // 10 x 5.625, the Google Slides default
pres.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
pres.title = "Cybercrime Triage AI - Phase 2 Review 1";
const C = pres.SchemeColor;

// ---------------- layouts ----------------
pres.defineSlideMaster({
  title: "TITLE",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.55, w: 8.8, h: 1.0, fontSize: 36, bold: true, color: C.text1, margin: 0, align: "left", valign: "bottom" }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: 0.6, y: 2.65, w: 8.8, h: 0.8, fontSize: 18, color: C.text2, margin: 0, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "who", type: "body", x: 0.6, y: 4.0, w: 8.8, h: 1.0, fontSize: 14, color: C.accent5, margin: 0, valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.4, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.6, fontSize: 26, bold: true, color: C.text1, margin: 0, align: "left", valign: "middle" }, text: "" } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.25, fontSize: 10, color: C.accent5, align: "right", margin: 0 },
});

// ---------------- helpers ----------------
let nameId = 0;
const nm = (p) => `${p}-${++nameId}`;

function slide(section, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}
function rect(s, x, y, w, h, opts = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: opts.r ?? 0.06,
    fill: { color: opts.fill ?? C.background1 },
    line: opts.line === null ? { type: "none" } : { color: opts.line ?? C.accent6, width: opts.lw ?? 1, dashType: opts.dash ?? "solid" },
    objectName: nm("box"),
  });
}
function text(s, t, x, y, w, h, opts = {}) {
  s.addText(t, { x, y, w, h, isTextBox: true, margin: opts.margin ?? 0, fontSize: opts.size ?? 14,
    color: opts.color ?? C.text1, bold: opts.bold ?? false, align: opts.align ?? "left",
    valign: opts.valign ?? "top", italic: opts.italic ?? false, objectName: nm("txt"),
    paraSpaceAfter: opts.space ?? 0, breakLine: false });
}
function bullets(s, items, x, y, w, h, size = 15, space = 6) {
  const runs = items.map((it, i) => {
    const o = { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: space };
    if (Array.isArray(it)) return it.map((r, j) => ({ text: r.text, options: { ...o, bold: !!r.bold, breakLine: j === it.length - 1 ? o.breakLine : false, bullet: j === 0 } }));
    return [{ text: it, options: o }];
  }).flat();
  s.addText(runs, { x, y, w, h, isTextBox: true, margin: 0, fontSize: size, color: C.text1, valign: "top", objectName: nm("list") });
}
function node(s, label, x, y, w, h, opts = {}) {
  rect(s, x, y, w, h, { fill: opts.fill ?? C.background2, line: opts.line ?? C.accent6 });
  const runs = [{ text: label, options: { bold: true, fontSize: opts.size ?? 10, color: C.text1, breakLine: !!opts.subtitle } }];
  if (opts.subtitle) runs.push({ text: opts.subtitle, options: { fontSize: 8.5, color: C.text2 } });
  s.addText(runs, { x, y, w, h, isTextBox: true, margin: 2, align: "center", valign: "middle", objectName: nm("node") });
}
function arrow(s, x1, y1, x2, y2) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.0001, h: Math.abs(y2 - y1) || 0.0001,
    flipH: x2 < x1, flipV: y2 < y1, line: { color: C.accent5, width: 1, endArrowType: "triangle" }, objectName: nm("arrow") });
}
const HEAD = { bold: true, color: C.text1, fill: { color: C.background2 } };
function table(s, rows, x, y, w, colW, size = 12, rowH = 0.32) {
  const data = rows.map((r, i) => r.map((c) => {
    const cell = typeof c === "object" ? c : { text: String(c) };
    return { text: cell.text, options: { ...(i === 0 ? HEAD : { color: C.text1 }), ...(cell.options || {}) } };
  }));
  s.addTable(data, { x, y, w, colW, fontSize: size, fontFace: "Arial", rowH, valign: "middle",
    border: { type: "solid", pt: 0.75, color: K.accent6 }, margin: [3, 6, 3, 6], objectName: nm("table") });
}
const done = (t = "Done") => ({ text: t, options: { color: C.accent2, bold: true } });
const prog = (t = "In progress") => ({ text: t, options: { color: C.accent3, bold: true } });
const next = (t = "Next") => ({ text: t, options: { color: C.accent5, bold: true } });

// =============== 1. Title ===============
pres.addSection({ title: "Title" });
{
  const s = pres.addSlide({ sectionTitle: "Title" });
  s.background = { color: "FFFFFF" };
  rect(s, 0, 0, 10, 0.18, { fill: C.accent1, line: null });
  rect(s, 0, 5.445, 10, 0.18, { fill: C.accent1, line: null });
  text(s, "PHASE 2  |  REVIEW 1", 0.8, 0.75, 8.4, 0.35, { size: 13, bold: true, color: C.accent1, align: "center" });
  text(s, "AGENTIC RAG FOR CYBERCRIME TRIAGE:\nELIMINATING GENERATIVE HALLUCINATIONS\nVIA DETERMINISTIC PLAYBOOKS",
    0.8, 1.3, 8.4, 1.7, { size: 26, bold: true, align: "center", valign: "middle", space: 4 });
  rect(s, 4.0, 3.25, 2.0, 0.04, { fill: C.accent1, line: null });
  text(s, "Presented by", 0.8, 3.55, 8.4, 0.3, { size: 13, color: C.accent5, align: "center" });
  text(s, "R Sridarsh  (23CS169)\nAravindh Rajaa  (23CS165)", 0.8, 3.9, 8.4, 0.75,
    { size: 16, bold: true, align: "center", space: 4 });
}

// =============== 2. Project overview ===============
pres.addSection({ title: "Project Overview" });
{
  const s = slide("Project Overview", "Project Overview");
  const col = (x, head, items) => {
    text(s, head, x, 1.05, 2.85, 0.35, { size: 16, bold: true, color: C.accent1 });
    bullets(s, items, x, 1.45, 2.85, 2.6, 13, 6);
  };
  col(0.5, "Problem", [
    "Lakhs of cybercrime complaints reach the national portal (NCRP) every year",
    "Victims don't know what to do first and lose the time when money can still be stopped",
    "Officers read and sort long, messy complaints (often Hinglish) by hand",
  ]);
  col(3.55, "Objectives", [
    "Find the official crime type of a complaint",
    "Understand what happened: money lost, when, how",
    "Give next steps, each taken from an official source",
    "Help officers decide which case to handle first",
  ]);
  col(6.6, "Scope", [
    "14 official crime categories, 29 sub-types",
    "Typed text or a screenshot",
    "Two users: citizen and cyber cell officer",
    "Official sources: RBI, I4C, CERT-In, NPCI, DoT, SEBI, MeitY",
  ]);
  rect(s, 0.5, 4.3, 9.0, 0.6, { fill: C.background2, line: null });
  text(s, "Core idea: the model only understands the complaint; every action shown comes from an official source.", 0.7, 4.3, 8.6, 0.6, { size: 14, bold: true, valign: "middle" });
}

// =============== 3-4. Phase 1 outcomes ===============
pres.addSection({ title: "Phase 1 Outcomes" });
{
  const s = slide("Phase 1 Outcomes", "Phase 1 Outcomes (Semester 7)");
  text(s, "What we built", 0.5, 1.05, 4.3, 0.35, { size: 16, bold: true, color: C.accent1 });
  bullets(s, [
    "A working prototype: complaint in, advice out",
    "Steps: clean input, detect greeting or complaint, search similar past complaints, LLM writes the advice, LLM checks its own answer, attach official steps",
    "Local LLM (Llama 3.2, 3B) with vector search",
    "Screenshot reading (OCR)",
    "Two web dashboards: citizen and cyber cell",
  ], 0.5, 1.45, 4.3, 3.4, 13, 6);
  text(s, "What we learned", 5.2, 1.05, 4.3, 0.35, { size: 16, bold: true, color: C.accent1 });
  bullets(s, [
    "The LLM was not reliable at picking the crime type",
    "Vector search alone missed exact keywords like OTP or UPI",
    "Advice steps were too general, and some sources were outdated",
    "We had no proper test of accuracy",
  ], 5.2, 1.45, 4.3, 2.4, 13, 6);
  rect(s, 5.2, 3.95, 4.3, 0.85, { fill: C.background2, line: null });
  text(s, "Phase 2 fixes each of these: a trained classifier, keyword + meaning search, checked official steps, and proper evaluation.", 5.35, 3.95, 4.0, 0.85, { size: 12, valign: "middle" });
}
{
  const s = slide("Phase 1 Outcomes", "What Changes from Phase 1 to Phase 2");
  table(s, [
    ["Area", "Phase 1", "Phase 2"],
    ["Crime type", "LLM guesses the label", "Trained model + vote of similar past cases"],
    ["Search", "Meaning search only", "Keyword + meaning search, then rerank"],
    ["Advice", "Few general steps", "Official steps from 36 documents, every line cited"],
    ["Safety", "LLM checks itself", "Code checks every answer; key steps always shown"],
    ["Requests", "Greeting or complaint", "Chat, help question, scam check, complaint"],
    ["Officer view", "Advice text", "Priority 1-5, similar and linked cases"],
    ["Testing", "Small sample", "Proper train / test split, compared with a published result"],
    ["Runs on", "Laptop", "AWS cloud"],
  ], 0.5, 1.05, 9.0, [1.6, 2.9, 4.5], 12, 0.4);
}

// =============== 5-6. Requirements ===============
pres.addSection({ title: "Project Requirements" });
{
  const s = slide("Project Requirements", "Functional Requirements");
  table(s, [
    ["#", "The system shall"],
    ["FR1", "Accept a complaint as typed text or a screenshot"],
    ["FR2", "Tell apart chat, a help question, a scam check and a complaint"],
    ["FR3", "Find the crime type (14 categories, 29 sub-types) with a confidence"],
    ["FR4", "Understand the complaint: money lost, when, how contacted, suspect phone / UPI / link"],
    ["FR5", "Give next steps where every action has an official source"],
    ["FR6", "Check if a message is a scam, and turn it into a complaint if the user was affected"],
    ["FR7", "Answer general help questions, using official sources when they apply"],
    ["FR8", "Give the officer a brief, a priority score and similar cases"],
    ["FR9", "Link complaints that share a phone number, UPI ID, link or account"],
  ], 0.5, 1.05, 9.0, [0.8, 8.2], 12, 0.37);
}
{
  const s = slide("Project Requirements", "Non-Functional Requirements");
  const items = [
    ["Trustworthy", "No action without an official source; invented numbers are removed"],
    ["Private", "Personal details are hidden before the cloud LLM sees the text"],
    ["Language", "English, Hinglish and informal text"],
    ["Low cost", "Pay only per request; whole project within a $40 cloud budget"],
    ["Scalable", "Serverless cloud services grow with the number of complaints"],
    ["Tested", "Fixed train / test split; 210 automated tests, all passing"],
  ];
  items.forEach(([h, d], i) => {
    const x = 0.5 + (i % 2) * 4.6, y = 1.1 + Math.floor(i / 2) * 1.25;
    rect(s, x, y, 4.4, 1.05, { fill: C.background2, line: null });
    text(s, h, x + 0.2, y + 0.3, 4.0, 0.45, { size: 20, bold: true, color: C.accent1, align: "center" });
  });
}

// =============== 7. System architecture (one, cloud) ===============
pres.addSection({ title: "System Architecture" });
{
  const s = slide("System Architecture", "System Architecture (AWS Cloud)");
  // left: user path
  const L = 0.35, LW = 1.45;
  node(s, "Citizen / Officer", L, 1.0, LW, 0.45, { subtitle: "web browser" });
  node(s, "CloudFront + S3", L, 1.75, LW, 0.45, { subtitle: "website" });
  node(s, "Cognito", L, 2.5, LW, 0.45, { subtitle: "login and roles" });
  node(s, "API Gateway", L, 3.25, LW, 0.45);
  node(s, "Cyber cell dashboard", L, 4.3, LW, 0.5, { subtitle: "cases, priority, links" });
  arrow(s, L + LW / 2, 1.45, L + LW / 2, 1.75);
  arrow(s, L + LW / 2, 2.2, L + LW / 2, 2.5);
  arrow(s, L + LW / 2, 2.95, L + LW / 2, 3.25);

  // middle: Lambda with the LangGraph flow
  const X = 2.05, W = 5.75, Y = 0.95, HH = 4.05;
  rect(s, X, Y, W, HH, { fill: C.background1, line: C.accent1, lw: 1.5 });
  text(s, "AWS Lambda  -  LangGraph flow", X + 0.12, Y + 0.05, 4, 0.28, { size: 11, bold: true, color: C.accent1 });
  arrow(s, L + LW, 3.47, X, 3.47);

  const bw = 1.27, gap = 0.12, x0 = X + 0.13;
  const col = (i) => x0 + i * (bw + gap);
  // row 1
  const r1 = Y + 0.4, h1 = 0.42;
  ["Read screenshot", "Clean input", "Hide personal data", "Understand request"].forEach((t, i) => {
    node(s, t, col(i), r1, bw, h1);
    if (i) arrow(s, col(i) - gap, r1 + h1 / 2, col(i), r1 + h1 / 2);
  });
  // row 2: branches
  const r2 = r1 + 0.75, h2 = 0.42;
  ["Chat reply", "Answer question", "Scam check"].forEach((t, i) => node(s, t, col(i), r2, bw, h2));
  node(s, "Classify crime", col(3), r2, bw, 0.62, { subtitle: "trained model + vote of similar past cases", fill: "E6F2F3", line: C.accent1 });
  // branch lines from "Understand request"
  const ux = col(3) + bw / 2, uy = r1 + h1;
  [0, 1, 2, 3].forEach((i) => arrow(s, ux, uy, col(i) + bw / 2, r2));
  // row 3
  const r3 = r2 + 0.95, h3 = 0.55;
  node(s, "Read complaint", col(3), r3, bw, h3);
  node(s, "Find official steps", col(2) - 0.35, r3, bw + 0.35, h3, { subtitle: "keyword + meaning search, then rerank", fill: "E6F2F3", line: C.accent1 });
  node(s, "Write advice", col(1) - 0.35, r3, bw - 0.1, h3);
  node(s, "Safety check", col(0), r3, bw - 0.45, h3, { size: 9.5 });
  arrow(s, col(3) + bw / 2, r2 + 0.62, col(3) + bw / 2, r3);
  arrow(s, col(3), r3 + h3 / 2, col(2) + bw, r3 + h3 / 2);
  arrow(s, col(2) - 0.35, r3 + h3 / 2, col(1) - 0.35 + bw - 0.1, r3 + h3 / 2);
  arrow(s, col(1) - 0.35, r3 + h3 / 2, col(0) + bw - 0.45, r3 + h3 / 2);
  // row 4
  const r4 = r3 + 0.85, h4 = 0.42;
  node(s, "Priority score", col(0), r4, bw + 0.3, h4);
  node(s, "Save & link cases", col(1) + 0.3, r4, bw + 0.3, h4);
  node(s, "Answer to the citizen + officer brief", col(2) + 0.55, r4, bw * 2 - 0.42 + gap, h4, { fill: C.background1 });
  arrow(s, col(0) + (bw - 0.45) / 2, r3 + h3, col(0) + (bw - 0.45) / 2, r4);
  arrow(s, col(0) + bw + 0.3, r4 + h4 / 2, col(1) + 0.3, r4 + h4 / 2);
  arrow(s, col(1) + 0.3 + bw + 0.3, r4 + h4 / 2, col(2) + 0.55, r4 + h4 / 2);
  arrow(s, X, r4 + h4 / 2, L + LW, 4.55);

  // right: AWS services and who uses them
  const R = 8.0, RW = 1.7;
  const svc = [
    ["Textract", "reads screenshots", "Read screenshot"],
    ["Bedrock LLM", "light LLM (Nova)", "Understand request, Read complaint, Write advice, Scam check, Answer question"],
    ["Bedrock Titan", "meaning search", "Classify crime, Find official steps"],
    ["S3", "model, search indexes, official documents", "Classify crime, Find official steps"],
    ["DynamoDB", "cases and links", "Save & link cases, dashboard"],
  ];
  let y = 0.95;
  const hs = [0.62, 0.95, 0.72, 0.85, 0.72];
  svc.forEach(([name, what, used], i) => {
    rect(s, R, y, RW, hs[i], { fill: C.background2, line: null });
    s.addText([
      { text: name, options: { bold: true, fontSize: 10, color: C.text1, breakLine: true } },
      { text: what, options: { fontSize: 8.5, color: C.text2, breakLine: true } },
      { text: "used by: " + used, options: { fontSize: 8, italic: true, color: C.accent1 } },
    ], { x: R + 0.06, y, w: RW - 0.12, h: hs[i], isTextBox: true, margin: 0, valign: "middle", objectName: nm("svc") });
    y += hs[i] + 0.08;
  });
  arrow(s, R, 2.9, X + W, 2.9);
}

// =============== 8-9. Modules ===============
pres.addSection({ title: "Module Description" });
{
  const s = slide("Module Description", "Module Description (1/2)");
  table(s, [
    ["Module", "What it does"],
    ["Read screenshot", "Reads the text from an uploaded image (OCR)"],
    ["Clean input + Hide personal data", "Tidies the text, finds phone / UPI / link / account numbers, hides personal details before the cloud LLM"],
    ["Understand request", "Decides if the message is chat, a help question, a scam check or a complaint (rules first, LLM if unsure)"],
    ["Classify crime", "Trained model reads the complaint and gives the crime type; a vote of the most similar past complaints corrects it"],
    ["Read complaint", "LLM writes a short summary: money lost, when, how contacted, what the victim already did"],
    ["Find official steps", "Searches the official steps and documents by keyword and meaning, then reranks the best matches"],
  ], 0.5, 1.05, 9.0, [2.5, 6.5], 12, 0.5);
}
{
  const s = slide("Module Description", "Module Description (2/2)");
  table(s, [
    ["Module", "What it does"],
    ["Write advice", "LLM writes the advice using only the steps found; every sentence points to its source"],
    ["Safety check", "Removes sentences without a source or with made-up numbers; always shows key steps (e.g. call 1930 when money is lost)"],
    ["Scam check", "Red flags and similar known scams are given to a light LLM, which decides if it is a scam and explains why; strong red flags are never called safe"],
    ["Answer question", "LLM answers general questions; when an official source matches, the answer uses and cites it"],
    ["Priority score", "1 to 5 from crime type, money lost, how recent, and threats; the reasons are shown"],
    ["Save & link cases", "Stores the case and links it to other complaints with the same phone, UPI ID or link"],
  ], 0.5, 1.05, 9.0, [2.0, 7.0], 12, 0.5);
}

// =============== 10. Technology stack ===============
pres.addSection({ title: "Technology Stack" });
{
  const s = slide("Technology Stack", "Technology Stack");
  table(s, [
    ["Area", "Used"],
    ["Languages", "Python, JavaScript"],
    ["AI / ML", "PyTorch, Hugging Face Transformers (HingRoBERTa), scikit-learn, Llama 3.2 via Ollama"],
    ["Search", "BM25 (keyword), ChromaDB + nomic embeddings (meaning), cross-encoder reranker"],
    ["Flow and backend", "LangGraph, FastAPI, Pydantic"],
    ["Frontend", "React, Vite, Tailwind CSS"],
    ["Documents", "EasyOCR, PyMuPDF, BeautifulSoup"],
    ["Cloud", "AWS Lambda, API Gateway, Bedrock, S3, CloudFront, DynamoDB, Cognito, Textract, Docker"],
    ["Tools", "uv, pytest, Git and GitHub, VS Code"],
    ["Hardware", "Laptop with RTX 3050 (4 GB) for training; CPU for running"],
  ], 0.5, 1.05, 9.0, [2.0, 7.0], 12, 0.37);
}

// =============== 11. Dataset ===============
pres.addSection({ title: "Dataset" });
{
  const s = slide("Dataset", "Dataset");
  text(s, "IndiaAI CyberGuard AI Hackathon 2024 (I4C, Ministry of Home Affairs): real complaints from the national cybercrime portal, in English and Hinglish", 0.5, 1.0, 9.0, 0.6, { size: 14 });
  const stats = [["1,24,915", "raw complaints"], ["1,14,942", "after cleaning"], ["14", "crime categories"], ["53", "median words"]];
  stats.forEach(([n, l], i) => {
    const x = 0.5 + i * 2.3;
    rect(s, x, 1.8, 2.1, 1.25, { fill: C.background2, line: null });
    text(s, n, x, 1.9, 2.1, 0.65, { size: 30, bold: true, color: C.accent1, align: "center", valign: "middle" });
    text(s, l, x, 2.55, 2.1, 0.35, { size: 13, align: "center", color: C.text2 });
  });
  bullets(s, [
    "Cleaning: removed empty texts and duplicates",
    "Split: 68,700 train, 17,175 validation, 29,067 test",
    "IIT Kanpur (arXiv 2412.16614) used this dataset to classify complaints into these 14 categories. We followed the same cleaning and split, so our results can be compared directly with theirs.",
  ], 0.5, 3.35, 9.0, 1.7, 13, 6);
}

// =============== 12. Implementation progress ===============
pres.addSection({ title: "Implementation Progress" });
{
  const s = slide("Implementation Progress", "Implementation Progress");
  table(s, [
    ["Part of the architecture", "Status"],
    ["Read screenshot, Clean input, Understand request, Chat reply", done()],
    ["Classify crime (trained model + similar cases)", done("Done, tested")],
    ["Read complaint, Find official steps, Write advice, Safety check", done("Done (local)")],
    ["Priority score, Save & link cases, citizen and officer dashboards", done("Done (local)")],
    ["Hide personal data", prog("Built, not yet connected")],
    ["Answer question (LLM first) and Scam check with LLM", prog()],
    ["Docker packaging", done()],
    ["AWS services (Lambda, Bedrock, S3, DynamoDB, Cognito, Textract)", next()],
  ], 0.5, 1.0, 9.0, [6.6, 2.4], 12, 0.43);
  text(s, "The whole flow runs end to end on the laptop today.", 0.5, 4.95, 9.0, 0.3, { size: 12, italic: true, color: C.text2 });
}

// =============== 13. Initial results ===============
pres.addSection({ title: "Initial Results" });
{
  const s = slide("Initial Results", "Initial Results");
  const A = path.join(__dirname, "review1_assets");
  const shots = [
    ["r1_intake.png", 1083, 1346, C.accent1, "1. Complaint in", "Text + SMS screenshot (UPI / OTP fraud)"],
    ["r2_citizen.png", 1085, 1278, C.accent3, "2. Citizen gets", "Crime type + cited steps (1930 first)"],
    ["r3_officer.png", 1782, 1781, C.accent2, "3. Officer gets", "Priority P5, cited brief, similar cases"],
  ];
  const PH = 2.75, PY = 0.95;
  shots.forEach(([f, w, h, c, head, sub], i) => {
    const cx = 0.5 + i * 3.05, cw = 2.85;
    const iw = Math.min(cw, PH * w / h), ih = iw * h / w;
    const ix = cx + (cw - iw) / 2;
    rect(s, ix - 0.04, PY - 0.04, iw + 0.08, ih + 0.08, { fill: c, line: null });
    s.addImage({ path: path.join(A, f), x: ix, y: PY, w: iw, h: ih });
    text(s, head, cx, PY + PH + 0.12, cw, 0.28, { size: 13, bold: true, color: c, align: "center" });
    text(s, sub, cx, PY + PH + 0.4, cw, 0.28, { size: 11, align: "center" });
  });
  rect(s, 0.5, 4.5, 9.0, 0.55, { fill: C.background2, line: null });
  text(s, "Phase 1 measured:  RAG + LLM 60.4% category  |  similar cases 57.4% hit@4  |  TF-IDF baseline 65.1% category",
    0.6, 4.5, 8.8, 0.55, { size: 11, align: "center", valign: "middle" });
}

// =============== 14. Challenges ===============
pres.addSection({ title: "Challenges Faced" });
{
  const s = slide("Challenges Faced", "Challenges Faced");
  table(s, [
    ["Challenge", "What we did"],
    ["Real data is messy, repeated and unbalanced", "Cleaned it, removed duplicates, used fair scores for rare crime types"],
    ["The LLM was weak at picking the crime type", "Trained a classifier; the LLM only reads and writes"],
    ["The LLM can make up facts or advice", "Every sentence must point to a source; a safety check removes the rest"],
    ["Some official sources were outdated", "Re-checked every source and noted the date"],
    ["Training crashed on a 4 GB laptop GPU", "Lower memory settings, save points and automatic restart"],
    ["Local LLM is slow (about 2 minutes per complaint)", "Move the LLM steps to AWS Bedrock"],
  ], 0.5, 1.05, 9.0, [4.1, 4.9], 12, 0.44);
}

// =============== 15. Work completed vs planned ===============
pres.addSection({ title: "Work Completed vs Planned" });
{
  const s = slide("Work Completed vs Planned", "Work Completed vs Planned");
  const done = [
    ["Dataset", "I4C NCRP complaints collected, cleaned and split"],
    ["Crime classifier", "Fine-tuned HingRoBERTa + vote of similar past cases"],
    ["Official playbooks", "79 steps, each cited to one of 34 official sources"],
    ["Search (RAG)", "Keyword + meaning search and rerank over playbooks and documents"],
    ["LangGraph flow", "Request type, scam check, cited advice, safety check, priority"],
    ["Web app", "Citizen and cyber cell dashboards, linked cases"],
    ["Tests + Docker", "210 automated tests; app packaged with Docker"],
  ];
  const planned = [
    ["GitHub", "Push the full code"],
    ["AWS", "Deploy on Lambda, Bedrock, S3, DynamoDB"],
    ["LLM features", "Help answers and scam check"],
    ["Privacy", "Hide personal data in the live flow"],
    ["Evaluation", "Full evaluation and research paper"],
  ];
  const box = (x, w, head, color, items, nameW) => {
    rect(s, x, 1.0, w, 4.0, { fill: C.background2, line: null });
    rect(s, x, 1.0, w, 0.06, { fill: color, line: null });
    text(s, head, x + 0.2, 1.15, w - 0.4, 0.35, { size: 16, bold: true, color });
    const rowH = 3.3 / Math.max(items.length, 5);
    items.forEach(([n, d], i) => {
      const y = 1.6 + i * rowH;
      text(s, n, x + 0.2, y, nameW, rowH, { size: 12, bold: true, valign: "middle" });
      text(s, d, x + 0.2 + nameW, y, w - 0.4 - nameW, rowH, { size: 11, color: C.text2, valign: "middle" });
    });
  };
  box(0.5, 5.45, "Completed", C.accent2, done, 1.8);
  box(6.15, 3.35, "Planned", C.accent3, planned, 1.3);
}

// =============== 16. Work plan ===============
pres.addSection({ title: "Work Plan for Next Review" });
{
  const s = slide("Work Plan for Next Review", "Work Plan for Next Review (4 weeks)");
  const weeks = [
    ["Week 1", "Move to AWS", ["Budget alarm", "Lambda + API Gateway", "LLM steps on Bedrock"]],
    ["Week 2", "Finish the cloud", ["Website on S3 + CloudFront", "Login with Cognito", "Cases in DynamoDB", "Screenshots with Textract", "Hide personal data, help answers, scam check with LLM"]],
    ["Week 3", "Evaluate everything", ["Crime type accuracy", "Search quality", "Advice: correct steps, sources, no made-up facts", "Scam check and request type", "Speed and cost per complaint"]],
    ["Week 4", "Research paper", ["Write the paper with the results", "Final check: one complaint per crime type", "Demo"]],
  ];
  weeks.forEach(([w, h, items], i) => {
    const x = 0.5 + i * 2.3;
    rect(s, x, 1.05, 2.15, 0.65, { fill: C.accent1, line: null });
    text(s, w, x, 1.08, 2.15, 0.3, { size: 13, bold: true, color: C.background1, align: "center" });
    text(s, h, x, 1.36, 2.15, 0.3, { size: 12, color: C.background1, align: "center" });
    rect(s, x, 1.8, 2.15, 2.75, { fill: C.background2, line: null });
    bullets(s, items, x + 0.15, 1.92, 1.9, 3.0, 11.5, 5);
    if (i < 3) arrow(s, x + 2.15, 1.375, x + 2.3, 1.375);
  });
}

// =============== 17. Thank you ===============
pres.addSection({ title: "Thank You" });
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Thank You" });
  s.addText("Thank You", { placeholder: "title" });
  s.addText("Questions and feedback", { placeholder: "sub" });
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
