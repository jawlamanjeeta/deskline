import { ArrowDown, ArrowRight, ArrowUp, AudioLines, CalendarCheck2, CalendarClock, CalendarSync, Check, Mic, Phone, Plus } from "lucide-react";
import Link from "next/link";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource-variable/space-grotesk";
import { CallAnimation } from "./landing-motion";
import styles from "./landing.module.css";

const features = [
  { title: "Answers in real time.", detail: "Talk naturally, ask follow-up questions, and interrupt when your plans change.", icon: Phone, href: "/demo", action: "Try a conversation" },
  { title: "Books by voice.", detail: "Deskline checks open times and books, moves, or cancels an appointment after the caller confirms.", icon: CalendarClock, href: "#how-it-works", action: "See the booking flow" },
  { title: "Keeps calendars in sync.", detail: "Confirmed changes flow to Google Calendar when the workspace has sync configured.", icon: CalendarSync, href: "/dashboard/settings#integrations", action: "View integrations" },
];

const footerGroups = [
  { title: "Product", links: [{ label: "Features", href: "#features" }, { label: "How it works", href: "#how-it-works" }, { label: "FAQ", href: "#faq" }] },
  { title: "Workspace", links: [{ label: "Overview", href: "/dashboard" }, { label: "Appointments", href: "/dashboard/appointments" }, { label: "Agent settings", href: "/dashboard/agent-settings" }] },
  { title: "Account", links: [{ label: "Sign in", href: "/sign-in" }, { label: "Reset password", href: "/forgot-password" }] },
];

const questions = [
  { title: "What can I try before setting up a workspace?", answer: "Use the live browser demo to hear the receptionist and ask it a question. Create a workspace to test it with your own services and schedule." },
  { title: "When does Deskline make a booking?", answer: "Deskline checks availability, reads back the appointment details, and waits for the caller to confirm before saving the change." },
  { title: "Do I need Google Calendar to take appointments?", answer: "Deskline saves appointments in the workspace schedule. If Calendar sync is configured for your workspace, confirmed changes are sent to Google Calendar too." },
];

function Brand() {
  return (
    <Link href="/" className={styles.brand} aria-label="Deskline home">
      <span className={styles.brandMark}><AudioLines size={20} aria-hidden="true" /></span>
      Deskline<span className={styles.brandDot} aria-hidden="true">.</span>
    </Link>
  );
}

function ditheredArt(index: number) {
  const characters = " .:+*#%@";
  return Array.from({ length: 28 }, (_, row) => Array.from({ length: 64 }, (_, column) => {
    const x = (column - 31.5) / 22;
    const y = (row - 13.5) / 13;
    const radius = Math.hypot(x, y);
    const angle = Math.atan2(y, x);
    const wave = index === 0 ? Math.sin(angle * 7 + radius * 3)
      : index === 1 ? Math.sin(angle * 4 - radius * 7.7)
        : Math.cos(radius * 16 + Math.sin(angle * 3) * .45);
    const threshold = ((column * 7 + row * 11) % 13) / 30;
    const level = Math.max(0, Math.min(characters.length - 1, Math.floor((wave * .55 + .31 + threshold) * (characters.length - 1))));
    return characters[level];
  }).join("")).join("\n");
}

function footerWave() {
  const glyphs = ".:+*#";
  return Array.from({ length: 23 }, (_, row) => Array.from({ length: 156 }, (_, column) => {
    const phase = column / 8.5;
    const envelope = Math.sin(Math.PI * column / 155) ** 1.7;
    const center = 11 + 5.5 * envelope * Math.sin(phase);
    const distance = Math.abs(row - center);
    const strength = Math.max(0, 1 - distance / (1.6 + envelope * 4));
    const level = Math.floor(strength * glyphs.length);
    return level ? glyphs[level - 1] : " ";
  }).join("")).join("\n");
}

export default function HomePage() {
  return (
    <div className={styles.site} id="top">
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <Brand />
          <nav className={styles.nav} aria-label="Main navigation">
            <a href="#features" className={styles.sectionLink}>Features</a>
            <a href="#how-it-works" className={styles.sectionLink}>How it works</a>
            <Link href="/sign-in">Sign in</Link>
            <Link href="/sign-up" className={styles.navWorkspace}>Create a workspace <ArrowRight size={15} aria-hidden="true" /></Link>
          </nav>
        </div>
      </header>

      <main>
        <section className={styles.heroScene} aria-labelledby="hero-title">
          <div className={styles.hero}>
            <div className={styles.heroCopy}>
              <p className={styles.kicker}><AudioLines size={16} aria-hidden="true" /> AI voice receptionist</p>
              <h1 id="hero-title">The front desk<br />that <em>picks up.</em></h1>
              <p className={styles.heroDescription}>Deskline answers questions, finds open times, and books appointments once the caller confirms.</p>
              <div className={styles.heroActions}>
                <Link href="/demo" className={styles.demoButton}><Mic size={17} aria-hidden="true" /> Try the live demo <ArrowRight size={17} aria-hidden="true" /></Link>
                <Link href="/sign-up" className={styles.workspaceButton}>Create a workspace</Link>
              </div>
            </div>
            <CallAnimation />
          </div>
          <a href="#how-it-works" className={styles.downLink}><ArrowDown size={16} aria-hidden="true" /> From call to calendar</a>
        </section>

        <section id="features" className={styles.features} aria-labelledby="features-title">
          <div className={styles.sectionHeading}><h2 id="features-title">What Deskline handles</h2><p>A receptionist for the conversation, the booking, and the change of plans.</p></div>
          <div className={styles.featureGrid}>
            {features.map(({ title, detail, icon: Icon, href, action }, index) => (
              <article className={styles.featureCard} key={title}>
                <div className={styles.featureArt} aria-hidden="true">
                  <pre>{ditheredArt(index)}</pre>
                  <span className={styles.featureIcon}><Icon size={29} strokeWidth={1.55} /></span>
                </div>
                <div className={styles.featureCopy}>
                  <h3>{title}</h3>
                  <p>{detail}</p>
                  <Link href={href}>{action} <ArrowRight size={16} aria-hidden="true" /></Link>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section id="how-it-works" className={styles.workflow} aria-labelledby="workflow-title">
          <div>
            <h2 id="workflow-title">From first call<br />to <em>confirmed booking.</em></h2>
            <Link href="/sign-up" className={styles.demoButton}>Create a workspace <ArrowRight size={16} aria-hidden="true" /></Link>
          </div>
          <ol className={styles.steps}>
            <li><h3>Set your availability</h3><p>Define your services, hours, and bookable resources.</p></li>
            <li><h3>Test your receptionist</h3><p>Try a browser call and ask Deskline to find an open time.</p></li>
            <li><h3>Confirm and sync</h3><p>Deskline saves the booking after the caller confirms.</p></li>
          </ol>
          <figure className={styles.preview} aria-label="Example of a call turning into a confirmed booking">
            <ol className={styles.dialogue} aria-label="Sample transcript">
              <li><strong>Caller</strong><p>Do you have a consultation on Tuesday?</p></li>
              <li><strong>Deskline</strong><p>I have 10:30 a.m. Shall I book it?</p></li>
              <li><strong>Caller</strong><p>Yes, please.</p></li>
            </ol>
            <div className={styles.bookingCard}>
              <h3><CalendarCheck2 size={21} aria-hidden="true" /> Appointment booked</h3>
              <p>Consultation · Tuesday at 10:30 a.m.</p>
              <span><Check size={16} aria-hidden="true" /> Confirmed by the caller</span>
            </div>
          </figure>
        </section>
        <section className={styles.faq} id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">Before you call</h2>
          <div>{questions.map(({ title, answer }) => <details key={title}>
            <summary>{title}<Plus size={17} aria-hidden="true" /></summary>
            <p>{answer}</p>
          </details>)}</div>
        </section>
      </main>

      <footer className={styles.footer}>
        <div className={styles.footerCard}>
          <div className={styles.footerLead}>
            <div><h2>Hear Deskline in action.</h2><p>Try a browser call, then set up a receptionist for your own schedule.</p></div>
            <div className={styles.heroActions}>
              <Link href="/demo" className={styles.demoButton}><Mic size={17} aria-hidden="true" /> Try the live demo <ArrowRight size={16} aria-hidden="true" /></Link>
              <Link href="/sign-up" className={styles.workspaceButton}>Create a workspace</Link>
            </div>
          </div>
          <div className={styles.footerMain}>
            <div className={styles.footerAbout}>
              <Brand />
              <p>Real-time voice and appointment booking.</p>
            </div>
            <nav className={styles.footerNav} aria-label="Footer navigation">
              {footerGroups.map(({ title, links }) => (
                <div key={title}>
                  <h2>{title}</h2>
                  <ul>{links.map(({ label, href }) => <li key={href}><Link href={href}>{label}</Link></li>)}</ul>
                </div>
              ))}
            </nav>
          </div>
          <div className={styles.footerBottom}>
            <small>© Deskline</small>
            <Link href="#top">Back to top <ArrowUp size={15} aria-hidden="true" /></Link>
          </div>
        </div>
        <div className={styles.footerArtwork} aria-hidden="true"><pre>{footerWave()}</pre></div>
      </footer>
    </div>
  );
}
