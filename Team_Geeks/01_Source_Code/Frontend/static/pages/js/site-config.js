/* SINGLE SOURCE for everything the pages cannot know. Empty = the page shows "To be supplied by the team".
   A value may be a string, or {mr:'',hi:'',en:''} when it differs by language. Phone and email become links on the Contact page.
   Never put a guessed value here: see docs/track8/PLACEHOLDERS.md. */
window.SITE_CONFIG = {
  entity: "Student prototype for HackFusion 4.0. Not a government service.",
  phone: "",
  email: "",
  address: "",
  hours: "",
  officerName: "",
  officerRole: "",
  helplines: "Emergency: 112 · Women helpline: 181 · Child helpline: 1098",
  responseTimes: "This is a prototype. We do not promise a response or resolution time.",
  privacyContact: "",
  rightsContact: "",
  retention: "Data is not deleted automatically, and no deletion date has been set.",
  processors: "Amazon Web Services (planned hosting), Sarvam AI (chat, voice and translation), Langfuse (processing traces) and OpenStreetMap (maps and place lookup).",
  sensitiveProcessors: "Complaints are stored on our hosting provider. Those our keyword check marks as sensitive are not sent to the chat model or worker translation. The check can miss some, and all voice audio goes to Sarvam AI for transcription.",
  governingLaw: "",
  minAge: "",
  termsContact: "",
  accessibilityContact: "",
  lastReviewed: "",
  hosting: "Planned: Amazon Web Services (AWS)"
};
