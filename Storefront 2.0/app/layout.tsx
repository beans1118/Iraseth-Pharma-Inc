import type { Metadata } from 'next';
import SiteHeader from '@/components/SiteHeader';
import SiteFooter from '@/components/SiteFooter';
import CartShell from '@/components/CartShell';
import './globals.css';
import './design.css';
export const metadata: Metadata = {title:{default:'Iraseth Pharma | Storefront 2.0',template:'%s | Iraseth Pharma — Storefront 2.0'},description:'Iraseth Pharma Incorporated provides integrated medical and diagnostic solutions for healthcare facilities in the Philippines.',metadataBase:new URL(process.env.NEXT_PUBLIC_REVIEW_ORIGIN||'http://localhost:3109'),robots:{index:false,follow:false},icons:{icon:'/brand/logo-mark.png'}};
export default function RootLayout({children,modal}:{children:React.ReactNode;modal:React.ReactNode}){return <html lang="en"><body className="design-growthpilot"><CartShell><SiteHeader/><main id="main-content" tabIndex={-1}>{children}</main><SiteFooter/>{modal}</CartShell></body></html>}
