"""One learner's state machine. Public views omit the tutor's answer keys."""

from dataclasses import dataclass, field
import re
from secrets import token_urlsafe
from time import monotonic
from .activities import build, completion, transfer, root_entry, fmt
from .math_engine import analyze, compare_lines
from .vision import Reading

TEXT = {
    "prerequisite": (
        "Try this smaller multiplication first. Which value is the product?",
        "Pehle chhota multiplication karo. Product ki value kya hai?",
    ),
    "review": (
        "Does this match your notebook? Check every sign and power.",
        "Kya yeh notebook se match karta hai? Har sign aur power check karo.",
    ),
    "square": (
        "When you square the bracket, which products must you keep?",
        "Bracket ka square karte waqt kaun se products lene chahiye?",
    ),
    "sign": (
        "Which terms does the negative multiplier reach?",
        "Negative multiplier kin terms par lagega?",
    ),
    "replay": (
        "Try a value. Should both expressions give the same result?",
        "Ek value chuno. Kya dono expressions ka result same hona chahiye?",
    ),
    "area": (
        "Tap a rectangle formed by multiplying the two different side lengths.",
        "Alag side lengths ko multiply karne se bana rectangle chuno.",
    ),
    "multiply": (
        "Which product contributes the constant term?",
        "Constant term kis product se aayega?",
    ),
    "cross": (
        "Which product uses one term from each kind?",
        "Kaun sa product dono alag terms use karta hai?",
    ),
    "repair": (
        "Rebuild the changed side of your line.",
        "Apni line ka badla hua side dobara banao.",
    ),
    "transfer": (
        "Try the same idea on a fresh expression.",
        "Naye expression par wahi idea lagao.",
    ),
    "next": (
        "Collect all terms on the left. Which expression equals zero?",
        "Sab terms left par lao. Kaun sa expression zero ke barabar hai?",
    ),
    "roots": (
        "Find every value that solves your original equation. Separate values with commas.",
        "Original equation ki saari values nikalo. Comma se alag likho.",
    ),
    "done": (
        "You repaired the line, applied the idea, and solved the original equation.",
        "Tumne line sudhaari, naya sawaal kiya aur original equation solve ki.",
    ),
    "end": (
        "Repair and transfer verified. Guided completion is unavailable for this problem.",
        "Repair aur naya sawaal sahi hain. Is sawaal ka guided finish available nahi hai.",
    ),
    "unsupported": (
        "This step is outside the algebra I can verify confidently.",
        "Yeh step mere supported algebra ke bahar hai.",
    ),
    "generic": (
        "These lines are mathematically different. Compare the indicated line with the one before it.",
        "In lines ka maths alag hai. Mark ki hui line ko pichhli line se milao.",
    ),
    "clear": (
        "Every checked transition preserves the mathematics.",
        "Check kiye gaye sabhi steps mein maths barabar hai.",
    ),
    "empty": (
        "Add your attempted steps below the question and try again.",
        "Sawaal ke neeche apne steps likho aur phir try karo.",
    ),
    "uncertain": (
        "I need a clearer reading before pointing to a mistake.",
        "Galti batane se pehle likha hua saaf samajhna zaroori hai.",
    ),
    "retry": (
        "Check the signs and try once more.",
        "Signs check karo aur phir try karo.",
    ),
    "visual_retry": (
        "Look for unequal side labels, or multiply the outside factor by the inside constant.",
        "Alag side labels dekho, ya baahar ke factor ko andar ke constant se multiply karo.",
    ),
    "roots_retry": (
        "Substitute your values in the original equation. Have you included every solution?",
        "Apni values original equation mein rakho. Kya saare solutions mile?",
    ),
    "transfer_retry": (
        "Let’s revisit your line, then try another fresh expression.",
        "Pehle apni line dobara dekho, phir ek aur naya expression try karo.",
    ),
}


CHALLENGE_RE = re.compile(
    r"(?:that(?:'?s|’s| is)?|this is|it(?:'?s|’s| is)|i (?:just )?(?:copied|rewrote|re-?wrote|wrote|put))\s+(?:down\s+)?(?:just\s+)?(?:the\s+)?(?:original\s+|given\s+)?question"
    r"|\b(?:line|step)\s+\d+\s+(?:is|was)\s+(?:just\s+)?(?:the\s+)?(?:original\s+|given\s+)?question\b"
    r"|\b(?:that|this|the)\s+(?:line|step)\s+(?:is|was)\s+(?:correct|right|fine|ok|okay|not\s+wrong)\b"
    r"|\b(?:line|step)\s+\d+\s+(?:is|was)\s+(?:correct|right|fine|ok|okay|not\s+wrong)\b"
    r"|\b(?:pointing|looking)\s+(?:at|to)\s+(?:the\s+)?wrong\s+(?:line|step)\b"
    r"|\bwrong\s+(?:line|step)\b"
    r"|\bi\s+(?:didn[’']?t|did\s+not)\s+write\s+that\b"
    r"|\b(?:misread|transcribed\s+wrong|wrongly\s+read)\b"
    r"|\b(?:recheck|re-check|reverify|check\s+again)\b",
    re.I,
)


def is_diagnosis_challenge(message):
    return bool(CHALLENGE_RE.search(message or ""))


@dataclass
class Tutor:
    reading: Reading
    image: bytes
    source: str
    language: str
    id: str = field(default_factory=lambda: token_urlsafe(24))
    touched: float = field(default_factory=monotonic)
    recognition: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    guidance: dict = field(default_factory=dict)
    chat: bool = False
    conversation: list = field(default_factory=list)
    active_activity: str | None = None
    initial_reading: Reading | None = None
    version: int = 1
    stage: str = "review"
    feedback: str = ""
    repaired: bool = False
    transferred: bool = False
    variant: int = 0
    value: int = 2
    task: dict | None = None
    result: dict = field(default_factory=dict)
    finish: tuple | None = None
    twin: tuple | None = None

    def begin(self):
        self.task = None
        self.finish = None
        self.twin = None
        self.feedback = ""
        if self.chat and not self.reading.question_uncertain:
            try:
                self.finish = completion(self.reading.question)
            except ValueError:
                self.finish = None
        lines = [s for s in self.reading.steps if s.role in ("main", "unclear")]
        steps = ["?" if s.uncertain or s.role == "unclear" else s.text for s in lines]
        self.result = analyze(
            "?" if self.reading.question_uncertain else self.reading.question, steps
        )
        index = self.result["first_error"]
        if index:
            self.task = build(
                ([self.reading.question] + steps)[index - 1], steps[index - 1]
            )
            self.stage = self.task["kind"] if self.task else "generic"
            try:
                self.finish = completion(self.reading.question)
            except ValueError:
                self.finish = None
        else:
            self.stage = {
                "NO_ATTEMPT": "empty",
                "NO_ERROR_IN_SUPPORTED_STEPS": "clear",
                "UNSUPPORTED": "unsupported",
                "UNCERTAIN": "uncertain",
            }[self.result["status"]]
            if self.stage == "unsupported" and (
                "?" in steps or self.reading.question_uncertain
            ):
                self.stage = "uncertain"

    def main_line_numbers(self):
        return [
            i for i, s in enumerate(self.reading.steps, 1) if s.role in ("main", "unclear")
        ]

    def visible_error(self):
        index = self.result.get("first_error")
        lines = self.main_line_numbers()
        if index and 1 <= index <= len(lines):
            visible_line = lines[index - 1]
            return visible_line, self.reading.steps[visible_line - 1].text
        return None, None

    def reverify_challenge(self, message):
        """Re-check confirmed reading and line mapping when a student challenges the diagnosis."""
        old_line, old_text = self.visible_error()
        old_result = dict(self.result)
        main_lines = self.main_line_numbers()
        steps = [
            "?" if self.reading.steps[i - 1].uncertain or self.reading.steps[i - 1].role == "unclear" else self.reading.steps[i - 1].text
            for i in main_lines
        ]
        fresh_result = analyze(
            "?" if self.reading.question_uncertain else self.reading.question, steps
        )
        diagnosis_updated = fresh_result != old_result
        if diagnosis_updated:
            self.repaired = False
            self.transferred = False
            self.active_activity = None
            self.begin()
        new_line, new_text = self.visible_error()
        main_lines = self.main_line_numbers()
        mentioned = re.search(r"\b(?:line|step)\s+(\d+)\b", message or "", re.I)
        disputed_line = None
        if mentioned:
            n = int(mentioned.group(1))
            if 1 <= n <= len(self.reading.steps):
                disputed_line = n
        if disputed_line is None:
            disputed_line = new_line or old_line or (main_lines[0] if main_lines else None)
        if disputed_line is None:
            return dict(
                outcome="no_steps",
                diagnosis_updated=diagnosis_updated,
                confirmed_question=self.reading.question,
                fallback_message=(
                    "Abhi koi solution line confirm nahi hai."
                    if self.language == "hinglish"
                    else "There are no confirmed solution lines to recheck yet."
                ),
            )
        step = self.reading.steps[disputed_line - 1]
        if step.role not in ("main", "unclear"):
            msg = (
                f"Line {disputed_line} ({step.text}) {step.role} ke roop mein mark hai, main solution mein nahi."
                if self.language == "hinglish"
                else f"Line {disputed_line} ({step.text}) is marked as {step.role}, so it is excluded from the main solution check."
            )
            return dict(
                outcome="non_main_line",
                disputed_line=disputed_line,
                disputed_text=step.text,
                confirmed_question=self.reading.question,
                diagnosis_updated=diagnosis_updated,
                current_error_line=new_line,
                current_error_text=new_text,
                fallback_message=msg,
            )
        idx = main_lines.index(disputed_line)
        preceding = (
            self.reading.question
            if idx == 0
            else self.reading.steps[main_lines[idx - 1] - 1].text
        )
        q_cmp = (
            "UNSUPPORTED"
            if self.reading.question_uncertain
            else compare_lines(self.reading.question, step.text)
        )
        prev_cmp = (
            "UNSUPPORTED"
            if (idx == 0 and self.reading.question_uncertain) or step.uncertain
            else compare_lines(preceding, step.text)
        )
        transitions = self.result.get("transitions", [])
        trans_status = transitions[idx]["status"] if idx < len(transitions) else "UNSUPPORTED"

        if diagnosis_updated and new_line is None and self.result.get("status") == "NO_ERROR_IN_SUPPORTED_STEPS":
            outcome = "diagnosis_updated_cleared"
            msg = (
                "Sahi kaha — dobara check karne par jin steps ko verify kar sake, unmein koi galti nahi mili."
                if self.language == "hinglish"
                else "Good catch — after rechecking, I found no mistake in the steps I could verify."
            )
        elif diagnosis_updated and new_line != old_line:
            outcome = "diagnosis_updated_moved"
            msg = (
                f"Sahi kaha — line {old_line} sahi hai. Dobara check karne par pehli galti line {new_line} par mili: {new_text}."
                if self.language == "hinglish"
                else f"Good catch — line {old_line} is valid. After rechecking, the first verified mistake is on line {new_line}: {new_text}."
            )
        elif q_cmp == "VALID" and new_line != disputed_line:
            outcome = "matches_question_valid"
            if new_line:
                msg = (
                    f"Line {disputed_line} ({step.text}) original sawaal se match karti hai aur sahi hai. Asli galti line {new_line} par hai: {new_text}."
                    if self.language == "hinglish"
                    else f"Line {disputed_line} ({step.text}) matches the original question and is valid. The first verified mistake is on line {new_line}: {new_text}."
                )
            else:
                msg = (
                    f"Line {disputed_line} ({step.text}) original sawaal se match karti hai aur sahi hai."
                    if self.language == "hinglish"
                    else f"Line {disputed_line} ({step.text}) matches the original question and is valid."
                )
        elif prev_cmp == "VALID" or trans_status in ("VALID", "DEPENDENT_CONTINUATION"):
            outcome = "line_verified_valid"
            if new_line and new_line != disputed_line:
                msg = (
                    f"Line {disputed_line} ({step.text}) pichhli line ke hisaab se sahi hai. Pehli galti line {new_line} par hai: {new_text}."
                    if self.language == "hinglish"
                    else f"Line {disputed_line} ({step.text}) is valid relative to the previous line. The first verified mistake is on line {new_line}: {new_text}."
                )
            else:
                msg = (
                    f"Line {disputed_line} ({step.text}) pichhli line ke hisaab se sahi hai."
                    if self.language == "hinglish"
                    else f"Line {disputed_line} ({step.text}) is valid relative to the previous line."
                )
        elif (
            idx == 0
            and q_cmp == "INVALID"
            and re.search(r"question|copied|rewrote|re-?wrote|didn[’']?t write|misread", message or "", re.I)
        ):
            outcome = "question_mismatch_possible_ocr"
            msg = (
                f"Confirm ki hui reading mein sawaal {self.reading.question} hai aur line {disputed_line} par {step.text} likha hai, isliye dono alag lag rahe hain. Agar asli sawaal {step.text} hai, toh 'Likhai sudhaaro' dabakar sawaal update karo."
                if self.language == "hinglish"
                else f"In the confirmed reading, the question is {self.reading.question} while line {disputed_line} says {step.text}, so they do not match. If {step.text} is the original question you rewrote, tap 'Edit reading and restart this problem' to update the question."
            )
        elif prev_cmp == "INVALID":
            outcome = "student_mistaken_verified_error"
            msg = (
                f"Maine line {disputed_line} ({step.text}) ko {preceding} se milakar phir check kiya — yeh dono mathematically barabar nahi hain."
                if self.language == "hinglish"
                else f"I rechecked line {disputed_line} ({step.text}) against {preceding}, and they are not mathematically equivalent."
            )
        else:
            outcome = "uncertain_or_unsupported"
            msg = (
                f"Main line {disputed_line} ({step.text}) ko automatically verify nahi kar pa raha hoon."
                if self.language == "hinglish"
                else f"I cannot independently verify line {disputed_line} ({step.text}) from this reading."
            )
        return dict(
            outcome=outcome,
            disputed_line=disputed_line,
            disputed_text=step.text,
            confirmed_question=self.reading.question,
            preceding_text=preceding,
            matches_question=(q_cmp == "VALID"),
            transition_status=trans_status,
            diagnosis_updated=diagnosis_updated,
            previous_error_line=old_line,
            current_error_line=new_line,
            current_error_text=new_text,
            fallback_message=msg,
        )

    def phrase(self, key):
        return TEXT[key][self.language == "hinglish"] if key else ""

    def available_activities(self):
        available = []
        if self.task:
            available.extend(
                ("replay", "visual", "prerequisite", "rebuild", "transfer")
            )
        if self.finish and (self.repaired or not self.task):
            available.extend(("next", "roots"))
        return available

    def open_activity(self, name):
        if name not in self.available_activities():
            return
        if name == "visual":
            self.stage = "replay"
            self.act("help", "")
        elif name == "transfer":
            self.variant += 1
            self.twin = transfer(self.task, self.variant)
            self.stage = name
        else:
            self.stage = "repair" if name == "rebuild" else name
        self.active_activity = self.stage

    def check_chat_answer(self, intent, value):
        """Check submitted text only against an exercise the learner can identify."""
        if intent == "check_roots" and "roots" in self.available_activities():
            answer = root_entry(value)
            if not answer:
                return None
            self.open_activity("roots")
            expected = self.finish[2]
            self.act("roots", value)
            if answer == expected:
                self.active_activity = None
                return (
                    "All the submitted solutions are correct. The problem is complete."
                )
            if answer < expected:
                return "The submitted value is correct, but there are more solutions."
            if answer & expected:
                return "Some submitted values work, but at least one does not."
            return "None of the submitted values solve the original equation."
        if (
            intent != "check_activity"
            or not self.active_activity
            or self.stage == "area"
        ):
            return None
        options = self.public()["activity"].get("options")
        if not options:
            return None
        if value not in options and self.stage != "prerequisite":
            return None
        if self.stage == "prerequisite" and not root_entry(value):
            return None
        previous = self.stage
        self.act("choose", value)
        if self.stage != previous:
            self.active_activity = None
        if self.stage != previous and self.stage != "replay":
            return "The submitted answer to the activity is correct."
        return "That value does not match the activity."

    def chat_message(self, role, text, source=None):
        self.conversation.append(dict(role=role, text=text, source=source))

    def public(self):
        stage, t = self.stage, self.task
        activity = {}
        if stage in ("square", "sign", "repair"):
            activity["options"] = t["options"]
        elif stage == "prerequisite":
            n = max(2, min(5, int(abs(t["b"]))))
            m = n if t["kind"] == "square" else -2
            activity.update(
                expression=f"({m}) × {n}",
                options=sorted({str(m * n), str(m * n + 1), str(m * n - 1)}),
            )
        elif stage == "transfer":
            activity.update(expression=self.twin[0], options=self.twin[1])
        elif stage == "next":
            activity["options"] = self.finish[0]
        elif stage == "replay":
            activity.update(
                variable=str(t["x"]),
                value=self.value,
                replay=[
                    {"label": s, "value": str(t[k].subs(t["x"], self.value))}
                    for s, k in [
                        (t["previous"].split("=")[t["side"]], "original"),
                        (t["attempt"].split("=")[t["side"]], "written"),
                    ]
                ],
            )
        elif stage == "area":
            activity.update(
                lengths=[int(t["a"] * self.value), int(t["b"])],
                labels=[fmt(t["a"] * t["x"]), fmt(t["b"])],
            )
        elif stage in ("multiply", "cross"):
            activity["options"] = self.product_options()[0]
        lines = []
        n = 0
        for row in self.reading.steps:
            status = "normal"
            if row.role in ("main", "unclear"):
                n += 1
                if n == self.result.get("first_error"):
                    status = "repaired" if self.repaired else "error"
                elif self.result.get("first_error") and n > self.result["first_error"]:
                    status = "paused"
            lines.append(dict(**row.model_dump(), status=status))
        return dict(
            id=self.id,
            version=self.version,
            stage=stage,
            language=self.language,
            source=self.source,
            question=self.reading.question,
            question_uncertain=self.reading.question_uncertain,
            alternatives=self.reading.alternatives,
            warnings=self.reading.warnings,
            coach=self.guidance.get("message"),
            coach_source=self.guidance.get("source"),
            steps=lines,
            image=f"/api/sessions/{self.id}/image",
            prompt=self.phrase(stage),
            feedback=self.phrase(self.feedback),
            activity=activity if not self.chat or self.active_activity else {},
            active_activity=self.active_activity,
            chat=self.chat,
            conversation=self.conversation,
            available_activities=self.available_activities() if self.chat else [],
            repaired=self.repaired,
            transferred=self.transferred,
            repair=t["answer"] if self.repaired else None,
        )

    def product_options(self):
        t = self.task
        if t["kind"] == "square":
            u, v = fmt(t["a"] * t["x"]), str(t["b"])
            return [f"{u} × {u}", f"{u} × {v}", f"{v} × {v}"], 1
        import re

        k = int(
            re.match(r"^[-−]\s*(\d+)", t["previous"].split("=")[t["side"]].strip())[1]
        )
        c = t["b"] / (-k)
        return [
            f"{k} × ({c})",
            f"−{k} × ({fmt(t['a'] * t['x'] / (-k))})",
            f"−{k} × ({c})",
        ], 2

    def act(self, action, value):
        s, t = self.stage, self.task
        self.feedback = ""
        if action == "language" and value in ("en", "hinglish"):
            self.language = value
        elif (
            s in ("square", "sign", "repair")
            and action == "choose"
            and value in t["options"]
        ):
            if value == t["answer"]:
                self.repaired = True
                self.variant += 1
                self.twin = transfer(t, self.variant)
                self.stage = "transfer"
            else:
                self.stage = "replay"
        elif s in ("square", "sign", "repair") and action == "help":
            self.stage = "replay"
        elif s == "replay" and action == "value" and value in ("1", "2", "3", "5"):
            self.value = int(value)
        elif s == "replay" and action == "retry":
            self.stage = "repair"
        elif s == "replay" and action == "help":
            if t["kind"] == "sign":
                self.stage = "multiply"
            else:
                self.stage = "area" if min(t["a"] * self.value, t["b"]) > 0 else "cross"
        elif s in ("area", "cross", "multiply") and action == "choose":
            if s == "area":
                correct = value in ("1", "2")
            else:
                opts, idx = self.product_options()
                correct = value == opts[idx]
            if correct:
                self.stage = "repair"
            else:
                self.feedback = "visual_retry"
        elif s == "prerequisite" and action == "choose":
            n = max(2, min(5, int(abs(t["b"]))))
            m = n if t["kind"] == "square" else -2
            if root_entry(value) == {m * n}:
                self.stage = "repair"
            else:
                self.feedback = "retry"
        elif s == "transfer" and action == "choose" and value in self.twin[1]:
            if value == self.twin[2]:
                self.transferred = True
                self.stage = "next" if self.finish else "end"
            else:
                self.stage, self.feedback = "replay", "transfer_retry"
        elif s == "next" and action == "choose" and value in self.finish[0]:
            if value == self.finish[1]:
                self.stage = "roots"
            else:
                self.feedback = "retry"
        elif s == "roots" and action == "roots":
            if root_entry(value) == self.finish[2]:
                self.stage = "done"
            else:
                self.feedback = "roots_retry"
        else:
            raise ValueError("Action unavailable at this step.")
