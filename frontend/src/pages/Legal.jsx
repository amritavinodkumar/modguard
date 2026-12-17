import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import Logo from '../components/Logo'
import Background from '../components/Background'
import { ThemeToggle } from '../components/ui'
import { api } from '../lib/api'

// Public pages required by Meta App Review and Google OAuth verification.
// They describe what this codebase actually does; the operator's name and contact email come from backend/.env.

const UPDATED = '17 December 2026'

function useOperator() {
  const [info, setInfo] = useState({ operator: 'the MODGUARD team', contact_email: '', public_url: window.location.origin })
  useEffect(() => { api('/public').then(setInfo).catch(() => {}) }, [])
  return info
}

const Contact = ({ email }) => email
  ? <a className="link" href={`mailto:${email}`}>{email}</a>
  : <span className="text-mist-400">the contact email listed by the operator</span>

function Page({ title, children }) {
  return (
    <div className="relative min-h-screen px-4 pb-16 pt-6 sm:px-6">
      <Background />
      <div className="fixed right-4 top-4 z-30"><ThemeToggle /></div>
      <div className="mx-auto max-w-3xl">
        <div className="flex items-center justify-between gap-4 py-4 pr-20"><Link to="/login"><Logo /></Link></div>
        <article className="card fade-in mt-6 p-6 sm:p-10">
          <Link to="/login" className="mb-6 inline-flex items-center gap-1.5 text-sm text-mist-400 transition hover:text-mist-100"><ArrowLeft size={14} /> Back to MODGUARD</Link>
          <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
          <p className="mt-2 text-sm text-mist-500">Last updated {UPDATED}</p>
          <div className="legal mt-8 space-y-6 text-[15px] leading-relaxed text-mist-300">{children}</div>
        </article>
        <LegalLinks className="mt-6 justify-center" />
      </div>
    </div>
  )
}

const H = ({ children }) => <h2 className="pt-2 text-lg font-semibold text-mist-100">{children}</h2>
const UL = ({ children }) => <ul className="list-disc space-y-1.5 pl-5">{children}</ul>

export function LegalLinks({ className = '' }) {
  return (
    <nav className={`flex flex-wrap gap-x-5 gap-y-1 text-xs text-mist-500 ${className}`}>
      <Link to="/privacy" className="transition hover:text-mist-100">Privacy policy</Link>
      <Link to="/terms" className="transition hover:text-mist-100">Terms of service</Link>
      <Link to="/data-deletion" className="transition hover:text-mist-100">Data deletion</Link>
    </nav>
  )
}

export function Privacy() {
  const { operator, contact_email: email, public_url: url } = useOperator()
  return (
    <Page title="Privacy policy">
      <p>MODGUARD ({url}) is a comment-moderation tool for Instagram and YouTube creators, operated by {operator}. This policy explains what MODGUARD collects, why, and how you can remove it.</p>
      <H>What we collect</H>
      <UL>
        <li><b>Your MODGUARD account:</b> name, email address and/or username, and a password stored only as a bcrypt hash.</li>
        <li><b>Connected platform accounts:</b> when you connect Instagram or YouTube, we store your account ID, username, display name, profile picture, follower and post counts, and the access token the platform gives us. Tokens are encrypted on our server and never sent to your browser. We never see or store your Instagram, Facebook or Google password; you sign in on Meta's or Google's own pages.</li>
        <li><b>Comments on your own posts and videos:</b> the comment text, the commenter's public username and ID, the time it was posted, and which of your posts it belongs to. MODGUARD can only read comments on content you own.</li>
        <li><b>Analysis and decisions:</b> the classification of each comment (for example harassment, spam or criticism), your creator preferences, and a history of the moderation actions you approved.</li>
      </UL>
      <H>How we use it</H>
      <UL>
        <li>To show you your comments, flag harmful ones, explain why, and carry out the moderation actions you confirm (hide, hold for review, reject or delete). Nothing is hidden or deleted without your confirmation.</li>
        <li>To check your connected accounts for new comments every few minutes.</li>
        <li>We do not sell your data, use it for advertising, or share it with anyone except the services below.</li>
      </UL>
      <H>Services that process data for us</H>
      <UL>
        <li><b>Meta (Instagram API)</b> and <b>Google (YouTube Data API)</b>, to read your comments and apply your moderation actions.</li>
        <li><b>Google Gemini API</b>, when enabled by the operator: comment text and the post title are sent to Google to be classified. Google's API terms apply.</li>
        <li><b>n8n</b>, if the operator has configured a workflow, receives the same comment text for analysis.</li>
        <li>Our hosting and database provider stores the data above.</li>
      </UL>
      <H>Google user data</H>
      <p>MODGUARD's use of information received from Google APIs adheres to the Google API Services User Data Policy, including the Limited Use requirements. YouTube data is used only to provide the moderation features you see in MODGUARD. By connecting YouTube you also agree to the YouTube Terms of Service (youtube.com/t/terms), and Google's Privacy Policy (policies.google.com/privacy) applies. You can revoke MODGUARD's access at any time at myaccount.google.com/permissions.</p>
      <H>How long we keep it</H>
      <p>We keep your data while your MODGUARD account exists. Disconnecting a platform deletes its stored token. Deleting your MODGUARD account permanently deletes your account, tokens, synced comments, analysis and moderation history. See <Link className="link" to="/data-deletion">Data deletion</Link>.</p>
      <H>Security</H>
      <p>Passwords are hashed, platform tokens are encrypted at rest, connections use HTTPS, and every query is limited to the signed-in user's own data.</p>
      <H>Contact</H>
      <p>Questions or requests: <Contact email={email} />.</p>
    </Page>
  )
}

export function Terms() {
  const { operator, contact_email: email } = useOperator()
  return (
    <Page title="Terms of service">
      <p>By creating a MODGUARD account or connecting a social media account, you agree to these terms. MODGUARD is provided by {operator}.</p>
      <H>The service</H>
      <p>MODGUARD reads comments on your own Instagram and YouTube content through the platforms' official APIs, analyses them with AI and rules, and recommends actions. It is a decision-support tool: <b>you</b> decide what happens to each comment.</p>
      <H>AI recommendations can be wrong</H>
      <p>Automatic analysis can misread sarcasm, slang, jokes or context, and can miss harmful comments. Review recommendations before acting. MODGUARD's labels are signals for your review, not findings about any person's intent.</p>
      <H>Your responsibilities</H>
      <UL>
        <li>Only connect accounts you own or are authorised to manage, and keep your MODGUARD password safe.</li>
        <li>Follow Instagram's and YouTube's own terms and community guidelines.</li>
        <li>Do not use MODGUARD to harass, profile or target the people who comment on your content.</li>
      </UL>
      <H>Moderation actions</H>
      <p>Hiding a comment can be undone. Holding or rejecting a YouTube comment can sometimes be reversed in YouTube Studio, but this is not guaranteed. Deleting an Instagram comment is permanent. MODGUARD cannot restore comments the platform has removed.</p>
      <H>Availability</H>
      <p>MODGUARD is provided "as is", without guarantees of availability or accuracy, and depends on Meta's and Google's APIs, which can change or limit access at any time. To the extent the law allows, the operator is not liable for losses arising from its use.</p>
      <H>Ending your use</H>
      <p>You can disconnect platforms or delete your account at any time in Settings. We may suspend accounts that misuse the service.</p>
      <H>Contact</H>
      <p><Contact email={email} /></p>
    </Page>
  )
}

export function DataDeletion() {
  const { contact_email: email } = useOperator()
  return (
    <Page title="Data deletion">
      <p>You can delete the data MODGUARD holds about you at any time. It takes effect immediately and cannot be undone.</p>
      <H>Delete everything</H>
      <ol className="list-decimal space-y-1.5 pl-5">
        <li>Sign in to MODGUARD.</li>
        <li>Open <b>Settings</b> and scroll to <b>Danger zone</b>.</li>
        <li>Click <b>Delete account</b> and confirm.</li>
      </ol>
      <p>This permanently deletes your MODGUARD account, stored platform tokens, synced comments, analysis results, preferences and moderation history.</p>
      <H>Disconnect one platform</H>
      <p>On <b>Connected Accounts</b>, click <b>Disconnect</b>. MODGUARD deletes the stored access token (and revokes it with Google for YouTube).</p>
      <H>Remove MODGUARD from your platform accounts</H>
      <UL>
        <li><b>Instagram:</b> Instagram → Settings → Website permissions → Apps and websites → remove MODGUARD.</li>
        <li><b>Facebook / Meta Business:</b> Facebook → Settings → Business integrations → remove MODGUARD.</li>
        <li><b>Google / YouTube:</b> myaccount.google.com/permissions → MODGUARD → Remove access.</li>
      </UL>
      <H>Can't sign in?</H>
      <p>Email <Contact email={email} /> from the address on your account, or include your Instagram / YouTube username, and we will delete your data and confirm by email.</p>
    </Page>
  )
}
