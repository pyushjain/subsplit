import type { Metadata, Viewport } from "next";
import { GeistSans } from "geist/font/sans";
import { siteUrl } from "./site-url";
import "./globals.css";

export const viewport: Viewport = { interactiveWidget: "resizes-content" };

const title = "SubSplit — Split bills. Save together.";
const description =
  "Find the best available card offer for a group meal, split the bill with friends and keep track of who owes what.";
const socialImage = {
  url: "/media/social-preview.jpg",
  alt: title,
  width: 1280,
  height: 640,
};

export const metadata: Metadata = {
  metadataBase: siteUrl,
  title,
  description,
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    siteName: "SubSplit",
    url: "/",
    title,
    description,
    images: [socialImage],
  },
  twitter: {
    card: "summary_large_image",
    title,
    description,
    images: [socialImage],
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={GeistSans.variable}>
      <body>{children}</body>
    </html>
  );
}
