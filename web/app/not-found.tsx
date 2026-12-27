import Link from "next/link";
import { Face } from "@/components/agents/Face";
import "./landing.css";

export default function NotFound() {
  return (
    <div className="landing lost">
      <Face name="wayfinder" tool="plan" size={260} className="lost-face" />
      <h1 className="lead">Nobody here has seen that page</h1>
      <p className="lead-text">The address may be old or mistyped.</p>
      <p className="lost-links"><Link href="/jobs/" className="pill">Your jobs</Link><Link href="/">Home</Link></p>
    </div>
  );
}
