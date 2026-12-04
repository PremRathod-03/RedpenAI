const root = document.querySelector("#workspace"),
  notice = document.querySelector("#notice"),
  lang = document.querySelector("#lang");
let session = null,
  busy = false,
  provider = "apple",
  draft = null;
const tr = (en, hi) => (lang.value === "hinglish" ? hi : en);
function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function btn(label, fn, cls) {
  const b = el("button", label, cls);
  b.onclick = fn;
  return b;
}
function card() {
  return el("section", undefined, "card");
}
async function api(path, init) {
  const r = await fetch(path, init);
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Please check your input.",
    );
  return data;
}
async function run(work) {
  if (busy) return;
  busy = true;
  root.inert = true;
  lang.disabled = true;
  notice.textContent = tr("Working…", "Ek pal…");
  try {
    session = await work();
    if (session) sessionStorage.setItem("redpen-session", session.id);
    else sessionStorage.removeItem("redpen-session");
    render();
    notice.textContent = "";
  } catch (e) {
    notice.textContent = e.message;
  } finally {
    busy = false;
    root.inert = false;
    lang.disabled = false;
  }
}
function act(action, value = "", extra = {}) {
  return run(() =>
    api("/api/respond", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: session.id,
        version: session.version,
        action,
        value,
        ...extra,
      }),
    }).then((d) => (d.reset ? null : d)),
  );
}
let releaseViewer = () => {};
function render() {
  releaseViewer();
  draft = null;
  root.replaceChildren();
  if (!session) {
    home();
    return;
  }
  lang.value = session.language;
  workspace();
}
function home() {
  root.append(
    el("p", tr("AI-powered Class 10 mathematics tutor", "Class 10 ka AI maths tutor"), "eyebrow"),
    el(
      "h1",
      tr(
        "Discover where your thinking went wrong.",
        "Samjho tumhari soch kis step par badli.",
      ),
    ),
    el(
      "p",
      tr(
        "Upload a photo of your handwritten maths solution. RedPen AI identifies where your reasoning went wrong and guides you towards discovering the correct solution yourself.",
        "Apna handwritten maths solution upload karo. RedPen AI tumhe woh step dhoondhne aur khud sudhaarne mein madad karta hai.",
      ),
      "intro",
    ),
  );
  const g = el("div", undefined, "grid"),
    u = card(),
    s = card();
  root.append(g);
  g.append(u, s);
  u.append(
    el("h2", tr("Read my notebook", "Meri notebook padho")),
    el(
      "p",
      tr(
        "Keep the page flat and well lit. Include the question and your steps in one column, with every sign and exponent in focus. Leave out personal details.",
        "Saaf photo lo. Sawaal upar aur steps neeche ek column mein rakho. Naam aur personal details hata do.",
      ),
    ),
  );
  const f = el("input");
  f.type = "file";
  f.accept = ".jpg,.jpeg,.jfif,.png,.webp,.heic,.heif,.hif,.avif,.bmp,.gif,.tif,.tiff,.jp2,.j2k,.pdf";
  f.setAttribute("aria-label", tr("Notebook photo", "Notebook photo"));
  f.hidden=true;
  const camera=el("input");camera.type="file";camera.accept="image/*";camera.setAttribute("capture","environment");camera.hidden=true;
  const drop=el("div",undefined,"drop"), preview=el("img"), caption=el("p",tr("Drop your notebook page here","Notebook ka page yahaan drop karo"));
  preview.hidden=true;preview.alt=tr("Selected notebook page","Chuna hua page");
  const controls=el("div",undefined,"actions");
  controls.append(btn(tr("Choose from gallery","Gallery se chuno"),()=>f.click()),btn(tr("Take a photo","Photo lo"),()=>camera.click()));
  const viewer=notebookViewer(preview,el("div",undefined,"photo"));viewer.hidden=true;
  drop.append(caption,controls,viewer);u.append(f,camera,drop);
  let selected=null, revision=0, rotation=0;
  const rotate=btn(tr("Rotate page","Page ghumaao"),()=>{if(selected){rotation=(rotation+90)%360;showFile(selected)}});
  controls.append(rotate);
  async function showFile(file){
    selected=file; const current=++revision;
    viewer.hidden=true;preview.hidden=true;preview.removeAttribute("src");
    if(!file)return;
    caption.textContent=file.name;
    if(file.size>32*1024*1024){selected=null;caption.textContent=tr("Choose a file under 32 MB.","32 MB se chhoti file chuno.");return}
    const data=new FormData(); data.append("image",file);data.append("page",page.value||"1");data.append("rotation",rotation);
    try{
      const response=await fetch("/api/preview",{method:"POST",body:data});
      if(!response.ok)throw Error((await response.json()).detail);
      const blob=await response.blob();
      if(current!==revision||!drop.isConnected)return;
      const url=URL.createObjectURL(blob);preview.onload=()=>{}; if(preview.dataset.url)URL.revokeObjectURL(preview.dataset.url);preview.dataset.url=url;
      preview.src=url;preview.hidden=false;viewer.hidden=false;
    }catch(e){if(current===revision)caption.textContent=e.message}
  }
  function pick(file){rotation=0;page.value="1";showFile(file)}
  f.onchange=()=>pick(f.files[0]);camera.onchange=()=>pick(camera.files[0]);
  drop.ondragover=e=>{e.preventDefault();drop.classList.add("over")};drop.ondragleave=()=>drop.classList.remove("over");
  drop.ondrop=e=>{e.preventDefault();drop.classList.remove("over");pick(e.dataTransfer.files[0])};
  u.append(el("small",tr("Up to 32 MB · JPEG, PNG, HEIC/HEIF, PDF, WebP, AVIF, TIFF, GIF, BMP or JPEG 2000.","32 MB tak · JPEG, PNG, HEIC/HEIF, PDF, WebP, AVIF, TIFF, GIF, BMP ya JPEG 2000.")));
  const pages = el("details"), pageLabel = el("label",tr("Page or frame number","Page ya frame number")), page = el("input");
  page.type="number";page.min="1";page.max="10000";page.value="1";
  page.onchange=()=>showFile(selected);
  pageLabel.append(page);pages.append(el("summary",tr("Choose a different page","Doosra page chuno")),pageLabel);u.append(pages);
  u.append(
    el(
      "p",
      provider === "gemini"
        ? tr(
            "Your selected page is sent to an online reading service. You can check every line before starting.",
            "Chuna hua page online padha jaayega. Shuru karne se pehle har line check kar sakte ho.",
          )
        : tr(
            "Your page is read on this device. Check each sign and power against your notebook.",
            "Page isi device par padha jaayega. Har sign aur power notebook se milao.",
          ),
      "muted",
    ),
    btn(
      tr("Read my notebook", "Meri notebook padho"),
      () => {
        if (!selected) {
          notice.textContent = tr(
            "Select a photo first.",
            "Pehle photo chuno.",
          );
          return;
        }
        const form = new FormData();
        form.append("chat", "true");
        if(!page.value || !page.checkValidity()){page.reportValidity();return;}
        form.append("rotation",rotation);form.append("page",page.value);form.append("image", selected);
        form.append("language", lang.value);
        run(() => api("/api/analyze", { method: "POST", body: form }));
      },
      "primary",
    ),
  );
  s.append(
    el("h2", tr("Try a practice page", "Practice page kholo")),
    el(
      "p",
      tr(
        "Practise expanding a squared bracket or distributing a negative factor. Each example includes the written steps.",
        "In printed examples ke saath transcription di gayi hai.",
      ),
    ),
  );
  s.append(el("p",tr("Available now: algebraic identities and sign distribution in one-variable equations. Geometry, trigonometry and other Class 10 topics are planned.","Abhi available: ek variable ki equations mein identities aur signs. Geometry, trigonometry aur doosre chapters aage aayenge."),"muted"));
  for (const [id, name] of [
    ["square", tr("Squaring a bracket", "Bracket ka square")],
    ["sign", tr("Distributing a minus", "Minus ka distribution")],
  ]) {
    const b = btn(
      "",
      () =>
        run(() =>
          api("/api/practice/" + id + "?language=" + lang.value, {
            method: "POST",
          }),
        ),
      "sample",
    );
    const im = el("img");
    im.src = "/samples/" + id + ".jpg";
    im.alt = "";
    b.append(im, el("span", name + " →"));
    s.append(b);
  }
}
function notebookViewer(img, sheet) {
  const viewer = el("div", undefined, "notebook-viewer");
  const frame = el("div", undefined, "notebook-frame");
  frame.tabIndex = 0;
  frame.setAttribute("aria-label", tr("Notebook view", "Notebook dekho"));
  sheet.append(img);
  frame.append(sheet);
  const tools = el("div", undefined, "actions viewer-tools");
  const level = el("output");
  let zoom = 1;
  function draw() {
    if (!img.naturalWidth || !frame.clientWidth) return;
    const ratio = img.naturalWidth / img.naturalHeight;
    sheet.style.width = `min(${100*zoom}cqw, ${100*ratio*zoom}cqh, ${img.naturalWidth*zoom}px)`;
    level.textContent = Math.round(zoom * 100) + "%";
    minus.disabled = zoom <= 1;
    plus.disabled = zoom >= 8;
  }
  function setZoom(n) {
    zoom = Math.max(1, Math.min(8,n));
    draw();
    if (zoom === 1) frame.scrollTo(0,0);
  }
  const minus = btn(tr("Zoom out","Chhota karo"), () => setZoom(zoom/1.5));
  const plus = btn(tr("Zoom in","Bada karo"), () => setZoom(zoom*1.5));
  tools.append(minus,level,plus,btn(tr("Reset zoom","Zoom reset"),()=>setZoom(1)),
               btn(tr("Fit to View","Poora page dekho"),()=>setZoom(1)));
  viewer.append(frame,tools);
  img.addEventListener("load",()=>setZoom(1));

  releaseViewer = () => {if(img.dataset.url)URL.revokeObjectURL(img.dataset.url)};
  let pan;
  frame.onpointerdown = e => {
    if(zoom<=1 || e.pointerType!=="mouse" || e.button!==0)return;
    pan=[e.clientX,e.clientY,frame.scrollLeft,frame.scrollTop];
    frame.setPointerCapture(e.pointerId);
    e.preventDefault();
  };
  frame.onpointermove=e=>{if(pan)frame.scrollTo(pan[2]+pan[0]-e.clientX,pan[3]+pan[1]-e.clientY)};
  frame.onpointerup=frame.onpointercancel=()=>{pan=null};
  return viewer;
}
function workspace() {
  const s = session,
    g = el("div", undefined, "grid"),
    paper = card(),
    panel = card();
  root.append(g);
  g.append(paper, panel);
  paper.append(
    el("div", s.source.startsWith("Live") ? tr("Uploaded notebook","Tumhari upload ki hui copy") : tr("Practice page · supplied steps","Practice page · diye hue steps"), "eyebrow"),
    el("h2", tr("Your notebook", "Tumhari notebook")),
  );
  const photo = el("div", undefined, "photo"),
    im = el("img");
  im.src = s.image;
  im.alt = tr("Original notebook page", "Original notebook page");
  paper.append(notebookViewer(im,photo));
  for (const row of s.steps) {
    if (row.box && row.status !== "normal") {
      const [y, x, Y, X] = row.box,
        b = el("span", undefined, "box " + row.status);
      Object.assign(b.style, {
        top: y / 10 + "%",
        left: x / 10 + "%",
        height: (Y - y) / 10 + "%",
        width: (X - x) / 10 + "%",
      });
      photo.append(b);
    }
  }
  paper.append(el("p", s.question, "formula"));
  const list = el("ol");
  for (const row of s.steps) {
    const labels = {
      error: tr("Check here", "Yahaan dekho"),
      paused: tr("Paused", "Ruka hua"),
      repaired: tr("Repaired", "Sudhaara"),
    };
    list.append(
      el(
        "li",
        row.text + (labels[row.status] ? " · " + labels[row.status] : ""),
        "formula " + row.status,
      ),
    );
  }
  paper.append(list);
  if(s.stage!=="review")paper.append(btn(tr("Edit reading and restart this problem","Likhai sudhaaro aur sawaal phir shuru karo"),()=>act("edit_reading")));
  if (s.repair)
    paper.append(
      el(
        "p",
        tr("Repaired side: ", "Sudhaara hua side: ") + s.repair,
        "repaired formula",
      ),
    );
  paper.append(btn(tr("Start over", "Phir shuru karo"), () => act("reset")));
  const stages = {
    review: ["Check the reading", "Likhai check karo"],
    square: ["Find the slip", "Galti dhoondo"],
    sign: ["Find the slip", "Galti dhoondo"],
    replay: ["Error replay", "Galti ko parakho"],
    area: ["Build the square", "Square banao"],
    multiply: ["Trace the sign", "Sign check karo"],
    cross: ["Pair the terms", "Terms milao"],
    repair: ["Tap to fix", "Tap karke sudhaaro"],
    transfer: ["Fresh challenge", "Naya sawaal"],
    next: ["Back to your equation", "Apni equation par lauto"],
    roots: ["Finish the problem", "Sawaal poora karo"],
    done: ["Notebook complete", "Notebook poori hui"],
  };
  if (s.chat) {
    panel.append(el("h2", tr("Notebook tutor", "Notebook tutor")));
    const conversation = el("div", undefined, "conversation");
    conversation.setAttribute("role", "log");
    conversation.setAttribute("aria-label", tr("Tutoring conversation", "Tutor se baatcheet"));
    for (const turn of s.conversation) {
      const entry = el("div", undefined, "turn " + turn.role);
      const speaker = turn.role === "student" ? tr("You", "Tum")
        : turn.source === "template" ? tr("Practice hint", "Practice hint")
        : turn.source === "activity" ? tr("Practice activity", "Practice activity")
        : turn.source === "verified" ? tr("Math check", "Maths check") : tr("Tutor", "Tutor");
      entry.append(el("strong", speaker), el("p", turn.text));
      conversation.append(entry);
    }
    panel.append(conversation);
    conversation.scrollTop = conversation.scrollHeight;
    if (s.conversation.at(-1)?.source === "unavailable") {
      const last = s.conversation.findLast(turn => turn.role === "student");
      if (last) panel.append(btn(tr("Retry message", "Phir bhejo"), () => act("ask", last.text)));
    }
    const form = el("form", undefined, "chat-composer");
    const input = el("input");
    input.required = true;
    input.type = "text";
    input.maxLength = 160;
    input.setAttribute("aria-label", tr("Message your tutor", "Tutor ko message bhejo"));
    input.placeholder = tr("Ask a question or explain your thinking", "Sawaal poochho ya apni soch samjhaao");
    const send = el("button", tr("Send", "Bhejo"), "primary");
    form.append(input, send);
    form.onsubmit = event => {
      event.preventDefault();
      if (input.value.trim()) act("ask", input.value.trim()).then(() => {
        document.querySelector(".chat-composer input")?.focus({preventScroll:true});
      });
    };
    panel.append(form);
    const names = {
      replay: ["Error Replay", "Galti ko parakho"], visual: ["Visual explanation", "Figure se samjho"],
      prerequisite: ["Warm-up", "Chhota sawaal"], rebuild: ["Check a repair", "Sudhaar check karo"],
      transfer: ["Try a fresh problem", "Naya sawaal try karo"], next: ["Check standard form", "Standard form check karo"],
      roots: ["Check solutions", "Jawaab check karo"],
    };
    if (s.available_activities.length) {
      const menu = el("details");
      const buttons = el("div", undefined, "actions");
      for (const name of s.available_activities)
        buttons.append(btn(tr(...names[name]), () => act("activity", name)));
      menu.append(el("summary", tr("Practice tools", "Practice tools")), buttons);
      panel.append(menu);
    }
    if (s.active_activity) panel.append(el("h3", tr(...(stages[s.stage] ?? ["Warm-up","Chhota sawaal"]))), el("p", s.prompt));
  } else {
    panel.append(el("h2", tr(...(stages[s.stage] || ["Notebook check", "Notebook check"]))), el("p", s.prompt));
  }
  const a = s.activity;
  if (s.source.startsWith("Manual"))panel.append(el("p",tr("Automatic reading failed. Enter the question and lines from your page, or start over to retry.","Reading nahi ho paayi. Photo se sawaal aur steps likho ya dobara try karo."),"unclear"));
  if (s.stage==="review") {
    if(s.alternatives?.length)panel.append(el("p",tr("Possible question readings: ","Sawaal ki mumkin readings: ")+s.alternatives.join(" / ")));
    for(const warning of (s.warnings||[]))panel.append(el("p",warning,"unclear"));
  }
  if (s.stage === "review") {
    review(panel);
    return;
  }
  const activity = s.chat ? s.active_activity : s.stage;
  if (a.expression) panel.append(el("h3", a.expression, "formula"));
  if (a.options) {
    const choices = el("div", undefined, "options");
    for (const label of a.options)
      choices.append(btn(label, () => act("choose", label)));
    panel.append(choices);
  }
  if (!s.chat && ["square", "sign", "repair", "replay"].includes(s.stage))
    panel.append(
      btn(tr("Still confused", "Samajh nahi aaya"), () => act("help")),
    );
  if (activity === "replay") {
    const row = el("div", undefined, "actions");
    for (const v of [1, 2, 3, 5])
      row.append(btn(a.variable + " = " + v, () => act("value", String(v))));
    panel.append(row, el("p", a.variable + " = " + a.value, "eyebrow"));
    for (const r of a.replay)
      panel.append(el("p", r.label + " → " + r.value, "formula"));
    if (!s.chat) panel.append(btn(tr("Try the repair", "Ab sudhaaro"), () => act("retry"), "primary"));
  }
  if (activity === "area") {
    const area = el("div", undefined, "area");
    const sizes = a.lengths.map((n) => n + "fr").join(" ");
    area.style.gridTemplateColumns = sizes;
    area.style.gridTemplateRows = sizes;
    for (let i = 0; i < 4; i++)
      area.append(
        btn(a.labels[i >> 1] + " × " + a.labels[i % 2], () =>
          act("choose", String(i)),
        ),
      );
    panel.append(area);
  }
  if (activity === "roots") {
    const form = el("form"),
      input = el("input");
    input.type = "text";
    input.required = true;
    input.maxLength = 160;
    input.setAttribute("aria-label", tr("Solutions", "Jawaab"));
    const submit = el(
      "button",
      tr("Check my values", "Meri values check karo"),
      "primary",
    );
    form.append(input, submit);
    form.onsubmit = (e) => {
      e.preventDefault();
      act("roots", input.value);
    };
    panel.append(form);
  }
  if (s.repaired) {
    const d = el("details"),
      pre = el("pre");
    d.append(
      el("summary", tr("Mathematical evidence", "Ganit ka saboot")),
      pre,
    );
    d.ontoggle = async () => {
      if (d.open)
        try {
          const e = await api("/api/sessions/" + s.id + "/evidence");
          pre.textContent = [
            e.previous + " → " + e.attempt,
            tr(
              "Original side minus written side",
              "Pehla side minus likha hua side",
            ) +
              " = " +
              e.difference,
            ...e.transitions.map((r) => r.step + " · " + ({VALID:tr("Equivalent step","Barabar step"),INVALID:tr("Changed the mathematics","Is step se maths badla"),DEPENDENT_CONTINUATION:tr("Follows from the earlier slip","Pichhli galti se aage badha"),PAUSED:tr("Paused","Ruka hua")}[r.status] || r.status)),
          ].join("\n");
        } catch (e) {
          pre.textContent = e.message;
        }
    };
    panel.append(d);
  }
}
function review(panel) {
  const s = session,
    q = el("input");
  q.type = "text";
  q.value = s.question;
  q.maxLength = 160;
  const label = el("label", tr("Question (math only)", "Sawaal (sirf maths)"));
  if(s.question_uncertain)label.append(el("small",tr(" · unclear reading"," · likhai aspasht hai"),"unclear"));
  label.append(q);
  panel.append(label);
  const rows = [],
    container = el("div");
  panel.append(container);
  function add(step) {
    const group = el("div", undefined, "reviewline"),
      input = el("input"),
      role = el("select");
    input.type = "text";
    input.maxLength = 160;
    input.value = step.text;
    input.setAttribute("aria-label", "Line " + (rows.length + 1));
    for (const [k, n] of [
      ["main", tr("Main", "Step")],
      ["rough", tr("Rough", "Rough")],
      ["crossed_out", tr("Crossed out", "Kata hua")],
      ["unclear", tr("Unclear", "Aspasht")],
    ]) {
      const o = el("option", n);
      o.value = k;
      role.append(o);
    }
    role.value = step.role === "unclear" && !step.student_unresolved ? "main" : step.role;
    if(step.uncertain || step.role==="unclear")group.append(el("small",tr("Check this OCR reading. Confirm accepts the text; choose Unclear if you cannot read it.","Aspasht line · photo se symbols milao"),"unclear"));
    if(step.alternatives?.length)group.append(el("small",step.alternatives.join(" / "),"unclear"));
    group.append(input, role);
    container.append(group);
    rows.push([input, role]);
  }
  s.steps.forEach(add);
  draft = () => ({
    question: q.value,
    steps: rows.map(([input, r]) => ({
      text: input.value,
      role: r.value,
      student_unresolved: r.value === "unclear",
      uncertain: r.value === "unclear",
    })),
  });
  panel.append(
    btn(tr("Add a line", "Line jodo"), () => {
      if (rows.length < 24) add({ text: "", role: "main" });
    }),
    btn(
      tr("Confirm my working →", "Mere steps check karo →"),
      () =>
        act("confirm", "", {
          chat: !new URLSearchParams(location.search).has("classic"),
          reading: {
            question: q.value,
            question_uncertain: !q.value.trim(),
            steps: rows.map(([input, r]) => ({
              text: input.value,
              role: r.value,
              uncertain: r.value === "unclear",
            })),
          },
        }),
      "primary",
    ),
  );
}
lang.onchange = async () => {
  const saved = draft?.();
  if (session) {
    await act("language", lang.value);
    if (saved && session.stage === "review") {
      Object.assign(session, saved);
      render();
    }
  } else render();
};
async function start() {
  try {
    const health = await api("/api/health");
    provider = health.provider;
    const id = sessionStorage.getItem("redpen-session");
    if (id) {
      try {
        session = await api("/api/sessions/" + encodeURIComponent(id));
      } catch {
        sessionStorage.removeItem("redpen-session");
      }
    }
  } catch (e) {
    notice.textContent = e.message;
  }
  render();
}
start();
