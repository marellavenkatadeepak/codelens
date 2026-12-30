import { redirect } from 'next/navigation';

// Older bookmarks can no longer exchange URL fragments for sessions.
export default function LegacyCallback() {
  redirect('/?signin=expired');
}
