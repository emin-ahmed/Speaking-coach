# Speaking coach for Mauritanians: design

Working name: **Speaking coach** (the final name is still open).
Owner: Emin (Mohamed Lemine Taleb Ahmed), Nouakchott.
Status: design agreed in conversation on 2026-12-04, ready for planning.

Who decided what: anything marked **(Emin)** was decided by the owner. Anything marked **(proposal)** is a reasoned default the builder may change, but should flag before doing so.

---

## 1. Intent and why

Many Mauritanians understand some French or English but **freeze when they have to speak**. That blocks them at the bank, in administration, at the doctor, in job interviews, at university and when travelling or emigrating. Private teachers who explain in Hassaniya are expensive and not always available. General AI tools (ChatGPT voice, Duolingo) exist, but people with a weak level can't even ask their questions in French or English, and those tools don't understand Hassaniya.

The product is a **mobile app for practicing spoken French and English**. The learner speaks with an AI coach in real-life situations. When stuck, the learner asks in **Hassaniya or Arabic** and gets the explanation in their own language, then goes back to speaking. (Emin)

Business model: B2C, paid by the learner through Mauritanian mobile money, operable remotely by one person. (Emin: SaaS with AI, B2C, run from anywhere.)

## 2. Users

- **The general public:** teenagers and adults for whom speaking French or English is a daily problem. (Emin)
- Typical needs: everyday French inside Mauritania (bank, administration, hospital, university courses taught in French); English and French for jobs, NGOs, studying abroad and emigration. (proposal, from research)
- Most users are on Android phones, often mid- or low-range, on mobile data. Internet reached about 46% of the population at the end of 2026. (research)
- Many users read Arabic better than Latin script. The app's interface must work in **Arabic (right-to-left) and French**. (proposal)

## 3. Goals

1. A learner can hold a spoken conversation in French or English on a real-life situation from the very first session.
2. At any moment the learner can ask a question in Hassaniya or Arabic and get an explanation in Hassaniya or Arabic.
3. After each session the learner gets a few clear corrections with the reason and the correct pronunciation.
4. Every mistake is **saved automatically** in a personal notebook and comes back in spaced, **spoken** review until it's mastered. Learners can also save any phrase by hand. (Emin: save mistakes to go back to them)
5. **The full history of conversations** is kept: text with mistakes highlighted, replay of both voices, and redoing the same situation. (Emin)
6. Learners pay small one-time packs through Bankily, Masrvi or Sedad, with no forced subscription. (proposal, see the open decision in section 9)
7. The cost of AI per session stays below what the session earns.

## 4. Non-goals (not in version 1)

- School curricula or bac preparation. (Emin rejected the bac tutor.)
- Written grammar courses or long theory lessons.
- Human tutors or a marketplace of teachers.
- Languages other than French and English.
- Practice inside WhatsApp. WhatsApp is used only for reminders and marketing. (Emin chose a mobile app; WhatsApp can't do live conversation or the notebook screens.)
- Hassaniya **speech** recognition. Version 1 takes Hassaniya and Arabic questions as text or spoken Arabic (see section 7).
- A web app.

## 5. Anti-goals (failure even if it technically works)

- **An empty chat box:** a thin wrapper around a general model with no situations, path or notebook. Users would just use ChatGPT.
- **Corrections so heavy that learners stop talking.** Speaking time comes first; corrections come after the conversation, a few at a time.
- **Hassaniya that sounds wrong or embarrassing.** All Hassaniya content and prompt examples must be checked by a native speaker.
- **Losing money on heavy users.** Every session must have a cost cap.
- **Keeping voices without consent,** or with no way to delete them.

## 6. The experience, screen by screen

The interface languages are Arabic (RTL) and French. The practice languages are French and English, selectable everywhere. (Emin: both languages)

### 6.1 Home
- A switch for the practice language (Français / English) at the top.
- "Continue" card for the current lesson.
- A list of **situations**, not grammar chapters. Version 1 proposal:
  - French: at the bank, at the administration, at the doctor, job interview, on the phone, at university, free conversation.
  - English: job interview, travel and airport, at work, studying abroad, free conversation.
- Each lesson is short, about 5 minutes. (proposal)
- A daily streak counter. (proposal)

### 6.2 Live conversation (the core)
- The coach opens with a line from the situation in the target language. The learner answers **by voice**, with a large microphone button (hold to talk; the builder may choose hands-free if it works reliably).
- The coach replies by voice, and the text of both sides is shown.
- **Ask for help at any time:** the learner types in Hassaniya or Arabic, or speaks in Arabic. The answer comes back in Hassaniya or Arabic, visually distinct from the practice (different color), and then the coach invites the learner to say the sentence in the target language.
- Buttons: "Help me" (a hint or the start of a phrase) and "Repeat" (the coach repeats, more slowly).
- The coach adapts its speed and vocabulary to the learner's level.

### 6.3 Feedback after the session
- Simple scores: fluency, pronunciation, new words. (The builder decides how pronunciation is scored; see section 7.)
- "Fix these": 3 to 5 corrections, each with the learner's phrase, the correct phrase, a short reason in Arabic or Hassaniya, and audio of the correct version.
- A "Practice again" button.

### 6.4 My mistakes (notebook)
- Every correction is saved automatically, with the original phrase, the correct phrase, the explanation, the language, the situation, the date and a link to the conversation.
- The learner can also save any phrase from a conversation by hand.
- Filters: to review, all, mastered.
- **Spaced review:** a mistake comes back after about 1 day, then 3, then 7, then 14 days. The learner must **say** the correct phrase out loud and the app checks it. After about 3 correct reviews in a row it becomes "Mastered." A failed review resets the interval. (proposal; exact intervals are the builder's call)
- A "Review N mistakes, about 3 minutes" card on top.

### 6.5 Conversation history
- A list of past sessions: situation, language, date, length, number of mistakes. Filter by language, and search.
- Opening a session shows the full transcript with mistakes highlighted, replay of the learner's audio and the coach's audio, and "Redo this situation."
- Retention (proposal): text is kept for as long as the account exists. Audio is kept for 30 days to control storage cost, and the app shows the learner this rule.

### 6.6 Placement (open, see section 9)
Default proposal: a 2-minute spoken placement test that new users can skip, after which the learner can still change their level by hand.

### 6.7 Payment
- A few free sessions (proposal: 3), then packs. Example packs: 10 sessions, an interview pack of 20 sessions with a mock interview, and a month with a daily minute cap. **The prices in the mockups are placeholders,** to be tested with real users.
- Session credits are tied to the account and work on both platforms.
- **How payment happens is constrained by the app stores; see section 8.**

### 6.8 Account and reminders
- Sign-in by phone number with a one-time code. The builder chooses SMS or WhatsApp delivery based on cost and deliverability in Mauritania. (proposal)
- Reminders, such as "5 mistakes to review today," by push notification. WhatsApp reminders are optional later.
- Settings: interface language, practice language, level, delete my recordings, delete my account.

## 7. Technical direction (all proposals; Emin handed over the how)

- **App:** one codebase for Android and iOS. Proposal: React Native with Expo (TypeScript), with good RTL support and over-the-air updates. Flutter is an acceptable alternative if the builder has a strong reason.
- **Backend:** Python (FastAPI) with PostgreSQL. Audio in S3-compatible object storage. Python fits the owner's ML background and leaves room for future in-house speech models.
- **Live voice:** use a hosted real-time speech-to-speech API (such as OpenAI Realtime or Gemini Live). The app connects with **short-lived tokens issued by the backend**; API keys never go in the app. The builder should compare quality on French and English spoken with a Mauritanian accent, latency on Mauritanian mobile networks, and cost per minute, then pick one, behind a thin interface so it can be swapped later.
- **Hassaniya and Arabic help:** in version 1, help questions come as typed text (Arabic script or Latin-script Hassaniya) or spoken Arabic. Explanations are generated in Arabic script in a Hassaniya register, guided by a system prompt that has native-checked examples. Hassaniya speech recognition is a later research track; public Hassaniya models today are weak (one community model reports about 57% word error rate).
- **Corrections and feedback:** after the session, the backend sends the transcript to an LLM that returns structured corrections (original, corrected, reason in Arabic or Hassaniya, category). Pronunciation scoring may use a dedicated pronunciation-assessment service for French and English. This is the builder's call.
- **Speech check during review:** the learner's spoken answer is transcribed and compared with the target phrase, tolerating small differences. The builder chooses the matching rule.
- **Cost control:** a maximum length per session, usage metered per user and per session, and alerts when cost per session nears the price.
- **Mobile data:** keep audio compressed, show a clear message when the connection is too weak for live conversation, and let the learner retry. There's no offline conversation in version 1.
- **Privacy:** ask for consent to record before the first session, let learners delete recordings and the account, and keep audio only as long as section 6.5 says.

### Core data (proposal, for the builder to refine)
- **User:** phone, interface language, level per practice language, free sessions left, credits.
- **Scenario:** language, title, goal, level range, opening line, coach instructions.
- **Session:** user, scenario, language, start and end, duration, scores, AI cost.
- **Turn:** session, speaker (learner or coach), text, audio link, whether it's a help exchange.
- **Mistake:** user, session, language, original, corrected, explanation (Arabic or Hassaniya), category, saved automatically or by hand, review state (due date, interval, correct streak, status).
- **Purchase:** user, pack, amount, channel, status, credits granted.

## 8. Constraints

- **App-store payment rules (important).** Google Play requires its own billing for apps sold through Play that accept payment for in-app digital content, and its alternative-billing programs cover only listed countries (EEA, US, and a few others). Apple's rule 3.1.3(b) lets an app unlock content bought elsewhere only if the same items are **also** available as in-app purchases in the app. So paying with Bankily, Masrvi or Sedad **inside** a store app is very likely not allowed. Section 9 lists the options. The builder must design payment around the option the owner picks, and must not put a mobile-money checkout inside the store apps.
- **Content checking:** a native Hassaniya speaker must review all Hassaniya explanations, examples and prompts before launch.
- **One person operates it,** possibly from abroad: no manual work per user, except possibly confirming payments at first.
- **Low-end Android phones and mobile data** must work acceptably.
- **Both stores must approve:** Apple and Google review, privacy disclosures for microphone use and audio storage, and test accounts for the reviewers.

## 9. Open decisions for Emin (the builder should not settle these alone)

1. **How users pay, given section 8** (most important). Options:
   - **A.** Store billing only (Google Play and Apple in-app purchase). This is compliant, but few Mauritanians have a card or store balance, and the stores take a commission.
   - **B.** Store billing in the apps, **plus** packs sold outside the app (for example on a simple website or by WhatsApp, paid by Bankily, Masrvi or Sedad), which credit the same account. Inside the app there would be no link or call to action to the outside payment. Rules on mentioning outside purchases are strict and differ between Apple and Google, so check them before launch.
   - **C.** On Android, also distribute the app outside Google Play (a direct APK download) with Bankily, Masrvi or Sedad inside that version; the iOS and Play versions follow A or B. This gives the most local payment, but users have to trust a direct download and you lose Play's discovery.
   - Also to check: whether Bankily, Masrvi or Sedad offer a merchant API for automatic payment confirmation, or whether confirmation starts manual.
2. **Placement:** a short spoken test (the default proposal) or self-chosen level.
3. **Prices of the packs,** to test with real users.
4. **The app's name.**

## 10. Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| WhatsApp bot | No install and everyone has it, but only voice notes back and forth (no live conversation) and no screens for the notebook, review or history | Rejected; used for reminders and marketing only |
| Mobile app for Android and iOS | Live conversation, a full notebook and history, and your own screens; requires installation and store review | **Chosen (Emin)** |
| Web app | No store rules on payment, but weaker microphone and audio handling on iPhones and feels less like a real app | Not chosen; could later serve as the payment website in option 9.1-B |

Earlier ideas dropped in the same conversation: an AI bac tutor (Emin: students can't ask questions in French or English and rely on teachers who speak Hassaniya), a job and paperwork assistant, and voice bookkeeping for shops.

## 11. How to know it works (proposal)

- Learners come back: share of new users active again after 7 days.
- Speaking time per learner per week.
- Mistakes moved to "Mastered."
- Share of users who buy a first pack after the free sessions.
- AI cost per session against revenue per session.

## 12. Suggested build order (proposal; the plan decides)

1. The conversation loop on one French situation (voice in and out, transcript, help in Arabic or Hassaniya).
2. Feedback and automatic saving of mistakes.
3. The mistakes notebook and spoken spaced review.
4. Conversation history with replay.
5. Every situation in both languages; RTL interface in Arabic and French; placement.
6. Accounts, credits and payment (following decision 9.1).
7. Store builds, privacy disclosures and a pilot with 20 to 30 real learners in Nouakchott.

## 13. Left to the builder

The framework details, the choice of speech provider after comparison, the database schema, the exact review intervals and matching rules, pronunciation scoring, the visual design within the screen structure above, and testing approach. Anything that changes the goals, non-goals, anti-goals or open decisions goes back to Emin.
