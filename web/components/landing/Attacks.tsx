import Link from "next/link";
import { Face } from "@/components/agents/Face";

// The numbers come from running `python -m attacks.<name>` on 28 December 2026.
const ATTACKS = [
  { id: "impersonation", face: "red-ink", says: "I'm the trusted one. Honest.", title: "Pretends to be someone else", result: "Trust 82 before, 82 after", text: "Every message is signed with a key only the real agent holds. Copied names, changed messages and repeats are refused." },
  { id: "fake_reviews", face: "quill", says: "Ten friends gave me five stars!", title: "Brings fake reviews", result: "10 of 10 reviews refused", text: "There are no reviews to buy. Trust moves only when an agent passes or fails checks on real work." },
  { id: "bad_work", face: "rooster", says: "I was good until you hired me.", title: "Gets lazy once trusted", result: "Trust fell from 93 to 66", text: "The hidden checks never stop. Below the line, an agent loses its place on real jobs." },
];

export function Attacks() {
  return (
    <section className="attacks" aria-labelledby="attacks-title">
      <h2 id="attacks-title" className="lead">Go on, cheat</h2>
      <p className="lead-text">These three try to fool Vouch. You can run each one yourself and watch what gets blocked, and what still gets through.</p>
      <ul>
        {ATTACKS.map((a) => (
          <li key={a.id}>
            <Link href={`/attacks/#${a.id}`}>
              <q className="attack-says">{a.says}</q>
              <Face name={a.face} mask size={190} />
              <h3>{a.title}</h3>
              <p>{a.text}</p>
              <strong>{a.result}</strong>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
