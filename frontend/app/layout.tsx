import './globals.css';
import type { Metadata } from 'next';
export const metadata: Metadata = { title:'CodeLens — AI Code Review', description:'Find bugs, security risks and code quality issues before you merge.' };
export default function RootLayout({children}:{children:React.ReactNode}) { return <html lang="en"><body>{children}</body></html>; }
