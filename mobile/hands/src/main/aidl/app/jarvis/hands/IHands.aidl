package app.jarvis.hands;
import app.jarvis.hands.ISaid;
/** One step at a time, as JSON. The answer comes back once, through said. */
interface IHands { oneway void ask(String step, ISaid said); }
