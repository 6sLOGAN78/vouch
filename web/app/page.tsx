import "./landing.css";
import { Apps } from "@/components/landing/Apps";
import { Build } from "@/components/landing/Build";
import { Cutouts } from "@/components/landing/Cutouts";
import { Done } from "@/components/landing/Done";
import { Ending } from "@/components/landing/Ending";
import { Errands } from "@/components/landing/Errands";
import { Hero } from "@/components/landing/Hero";
import { MeetAgents } from "@/components/landing/MeetAgents";
import { Network } from "@/components/landing/Network";
import { Night } from "@/components/landing/Night";
import { Questions } from "@/components/landing/Questions";
import { Show } from "@/components/landing/Show";
import { TopBar } from "@/components/landing/TopBar";
import { WorkCards } from "@/components/landing/WorkCards";

export default function HomePage() {
  return (
    <div className="landing">
      <TopBar />
      <main id="main-content">
        <Night><Hero /><Show /><Network /></Night>
        <Cutouts />
        <WorkCards />
        <MeetAgents />
        <Errands />
        <Done />
        <Build />
        <Apps />
        <Questions />
      </main>
      <Ending />
    </div>
  );
}
