// Blox Combo Finder — Firebase settings.
// From Firebase console › Project settings › General › Your apps › (Web app).
// These values are meant to be public; your data is protected by firestore.rules, not by hiding this file.
export const firebaseConfig = {
  apiKey: "AIzaSyB6XCyARoZRhhVyW_q4N0LCxI3StNnf4SU",
  authDomain: "bloxfruit-combo-finder.firebaseapp.com",
  projectId: "bloxfruit-combo-finder",
  storageBucket: "bloxfruit-combo-finder.firebasestorage.app",
  messagingSenderId: "307130996495",
  appId: "1:307130996495:web:bf142c6317ad3effc9907a",
};

// Phone sign-in sends real text messages and needs Firebase's paid Blaze plan.
// Change false to true once Phone is enabled in Authentication › Sign-in method.
export const PHONE_LOGIN = false;
