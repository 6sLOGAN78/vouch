import "./landing.css";
import { AnyWork } from "@/components/landing/AnyWork";
import { Attacks } from "@/components/landing/Attacks";
import { Checking } from "@/components/landing/Checking";
import { Ending } from "@/components/landing/Ending";
import { Hero } from "@/components/landing/Hero";
import { ListAgent } from "@/components/landing/ListAgent";
import { Questions } from "@/components/landing/Questions";
import { SpotIt } from "@/components/landing/SpotIt";
import { Working } from "@/components/landing/Working";

export default function HomePage() {
  return (
    <div className="landing">
      <main id="main-content">
        <Hero />
        <AnyWork />
        <Checking />
        <SpotIt />
        <Attacks />
        <Working />
        <ListAgent />
        <Questions />
      </main>
      <Ending />
    </div>
  );
}
