import { BackToTop } from "@/components/BackToTop";
import { CookieBanner } from "@/components/CookieBanner";
import { GoogleAnalytics } from "@/components/legal/ConConsenso";
import { Footer, Header, Topbar } from "@/components/Header";
import { WhatsappFab } from "@/components/WhatsappFab";

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Topbar />
      <Header />
      <main className="mx-auto max-w-6xl px-4 sm:px-6 py-8 sm:py-10">{children}</main>
      <Footer />
      <WhatsappFab />
      <BackToTop />
      <CookieBanner />
      <GoogleAnalytics />
    </>
  );
}
