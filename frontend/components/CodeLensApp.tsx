'use client';
import { useEffect, useState, type CSSProperties, type ReactNode } from 'react';
import { ArrowUpRight, CheckCircle2, ChevronRight, Code2, FileCode2, GitPullRequest, History, Loader2, LockKeyhole, Zap } from 'lucide-react';
import GithubIcon from './GithubIcon';
import { analyzeCode, analyzeGithub, analyzePullRequest, getReviews, getReview, me, githubAuthUrl, getGithubRepos, queueGithubJob, queuePullRequestJob, getJob, getJobs, logout as apiLogout, Finding, ReviewResult, GitHubRepo, DiffFile, Job } from '../lib/api';
import { type AuthUser } from '../lib/auth';
import SocialAuth from './SocialAuth';
import AuthPanel from './AuthPanel';

const sample = `import os\n\nAPI_KEY = "sk_live_example_123456"\n\ndef get_user(user_id):\n    query = f"SELECT * FROM users WHERE id = {user_id}"\n    try:\n        print("Running query", query)\n        return db.execute(query)\n    except Exception:\n        return None\n\ndef calculate_total(items):\n    return eval(items)\n`;
const severityClass = (s:string) => `sev sev-${s.toLowerCase()}`;

export default function CodeLensApp(){
  const [tab,setTab]=useState<'code'|'github'|'pull-request'|'history'>('code');
  const [code,setCode]=useState(sample); const [language,setLanguage]=useState('python'); const [title,setTitle]=useState('Checkout service review');
  const [repo,setRepo]=useState(''); const [useAi,setUseAi]=useState(true); const [loading,setLoading]=useState(false); const [error,setError]=useState('');
  const [result,setResult]=useState<ReviewResult|null>(null); const [history,setHistory]=useState<any[]>([]); const [selected,setSelected]=useState<string>('all');
  const [user,setUser]=useState<AuthUser|null>(null); const [authChecking,setAuthChecking]=useState(true);
  const [repos,setRepos]=useState<GitHubRepo[]>([]); const [loadingRepos,setLoadingRepos]=useState(false);
  const [prNumber,setPrNumber]=useState(''); const [postComments,setPostComments]=useState(false);
  const [background,setBackground]=useState(false); const [job,setJob]=useState<Job|null>(null); const [jobsList,setJobsList]=useState<Job[]>([]);

  useEffect(()=>{me().then(setUser).catch(()=>{}).finally(()=>setAuthChecking(false));},[]);
  useEffect(()=>{if(!user)return; getReviews().then(setHistory).catch(()=>{}); getJobs().then(setJobsList).catch(()=>{});},[user]);

  useEffect(()=>{
    if(!job||(job.status!=='queued'&&job.status!=='running'))return;
    const timer=setInterval(async()=>{
      try{
        const updated=await getJob(job.id); setJob(updated);
        setJobsList(list=>list.map(item=>item.id===updated.id?updated:item));
        if(updated.status==='completed'&&updated.result){setResult(updated.result);setHistory(await getReviews());}
      }catch(e){setError(e instanceof Error?e.message:'Could not check job status');}
    },1500);
    return ()=>clearInterval(timer);
  },[job?.id,job?.status]);

  const loadRepos=async()=>{
    setLoadingRepos(true); setError('');
    try { const data=await getGithubRepos(); setRepos(data); if(data.length) setRepo(data[0].full_name); }
    catch(e){ setError(e instanceof Error?e.message:'Could not load repositories'); }
    finally { setLoadingRepos(false); }
  };
  useEffect(()=>{if((tab==='github'||tab==='pull-request') && user?.github_login && !repos.length) loadRepos();},[tab,user,repos.length]);

  const connectGithub=async()=>{
    try { const {url}=await githubAuthUrl(); window.location.href=url; }
    catch(e){ setError(e instanceof Error?e.message:'Could not connect GitHub'); }
  };
  const limit=100_000;
  const length=Array.from(code).length;
  const run=async()=>{
    if(tab==='code' && length>limit)return;
    setLoading(true);setError('');setResult(null);
    try{
      if(background&&(tab==='github'||tab==='pull-request')){
        const queued = tab==='pull-request'
          ? await queuePullRequestJob({repository:repo,pull_number:Number(prNumber),use_ai:useAi,post_comments:postComments})
          : await queueGithubJob({repository:repo,use_ai:useAi});
        setJob(queued);setJobsList(await getJobs());return;
      }
      const data = tab==='pull-request'
        ? await analyzePullRequest({repository:repo,pull_number:Number(prNumber),use_ai:useAi,post_comments:postComments})
        : tab==='github'
          ? await analyzeGithub({repository:repo,use_ai:useAi})
          : await analyzeCode({code,language,title,use_ai:useAi});
      setResult(data);setHistory(await getReviews());
    }catch(e){setError(e instanceof Error?e.message:'Something went wrong');}
    finally{setLoading(false)}
  };
  const openReview=async(id:number)=>{try{const data=await getReview(id);setResult(data);setTab('code');}catch(e){setError(e instanceof Error?e.message:'Unable to load review')}};
  const logout=async()=>{try{await apiLogout();}catch{}setUser(null);setResult(null);setHistory([]);setRepos([]);setJob(null);setJobsList([]);};

  if(authChecking) return <main className="cl-auth"><div className="cl-auth-frame"><div className="cl-hint">Checking your session…</div></div></main>;
  if(!user) return <AuthPanel onAuth={setUser}/>;

  const findings=result?.findings||[]; const visible=findings.filter(f=>selected==='all'||f.severity===selected); const count=(s:string)=>findings.filter(f=>f.severity===s).length;
  return <main className="cl-page">
    <header className="cl-header">
      <div className="cl-header-inner">
        <div className="cl-brand">
          <span className="cl-mark"><Code2 size={18}/></span>
          <span className="cl-wordmark">CodeLens</span>
          <span className="cl-brand-note">Code review</span>
        </div>
        <div className="cl-session">
          <span className="cl-status"><span className="cl-status-dot"/> Engine ready</span>
          <span className="cl-user">{user.github_login?`@${user.github_login}`:user.username}</span>
          {!user.github_login&&<button onClick={connectGithub} className="key key-sm"><GithubIcon size={13}/> Connect repositories</button>}
          <button onClick={logout} className="key key-sm">Log out</button>
        </div>
      </div>
    </header>

    <div className="cl-body">
      <SocialAuth account/>
      <section className="cl-intro">
        <div>
          <h1>Review code</h1>
          <p>Run static analysis on a snippet, repository or pull request. Every finding maps to a line and a fix.</p>
        </div>
        <div className="cl-intro-meta">
          {tab==='code' && <span>100,000 character limit</span>}
          <span>Code is never executed</span>
        </div>
      </section>

      <div className="cl-grid">
        <section className="cut cl-panel">
          <div className="cl-panel-head">
            <div><h2>Input</h2><p>Choose a source and run the review.</p></div>
            <span className="cl-count">{history.length} saved</span>
          </div>

          <div className="tab-tray" role="tablist">
            <Tab active={tab==='code'} onClick={()=>setTab('code')} icon={<FileCode2 size={13}/>}>Paste code</Tab>
            <Tab active={tab==='github'} onClick={()=>setTab('github')} icon={<GithubIcon size={13}/>}>GitHub repo</Tab>
            <Tab active={tab==='pull-request'} onClick={()=>setTab('pull-request')} icon={<GitPullRequest size={13}/>}>Pull request</Tab>
            <Tab active={tab==='history'} onClick={()=>setTab('history')} icon={<History size={13}/>}>History</Tab>
          </div>

          {tab==='code'&&<>
            <div className="cl-field-row">
              <label className="cl-field"><span>Title</span><input value={title} onChange={e=>setTitle(e.target.value)} placeholder="Review title" className="cl-input"/></label>
              <label className="cl-field"><span>Language</span><select value={language} onChange={e=>setLanguage(e.target.value)} className="cl-select"><option value="python">Python</option><option value="javascript">JavaScript</option><option value="typescript">TypeScript</option><option value="java">Java</option><option value="go">Go</option><option value="text">Other</option></select></label>
            </div>
            <div className="cl-editor">
              <div className="cl-editor-head"><span className="cl-file">{language==='python'?'main.py':`main.${language==='typescript'?'ts':language==='javascript'?'js':language}`}</span><span>{code.split('\n').length} lines</span></div>
              <textarea aria-label="Source code" aria-describedby="capacity" aria-invalid={length>limit} spellCheck={false} value={code} onChange={e=>setCode(e.target.value)} className="cl-textarea" placeholder="Paste your code here..."/>
            </div>
            <div className="cl-editor-foot"><span id="capacity">
              <meter aria-label="Snippet length" max={limit} value={Math.min(length,limit)}/>
              {length.toLocaleString('en-US')} / 100,000 characters
              {length>limit && <strong role="alert"> · Shorten by {length-limit}</strong>}
            </span><button onClick={()=>setCode(sample)} className="cl-link">Load sample</button></div>
          </>}

          {tab==='github'&&<div className="cl-source">
            <div className="cl-source-head">
              <span className="cl-source-icon"><GithubIcon size={17}/></span>
              <div><h3>Review a connected repository</h3><p>CodeLens inspects up to 12 supported source files from the default branch.</p></div>
            </div>
            {!user.github_login?<div className="cl-source-body">
              <button onClick={connectGithub} className="key key-primary"><GithubIcon size={14}/> Connect GitHub to choose a repository</button>
              <p className="cl-hint">Your token is encrypted and used only to read repositories.</p>
            </div>
            :loadingRepos?<div className="cl-inline-status"><Loader2 size={14} className="spin"/> Loading repositories…</div>
            :repos.length?<div className="cl-source-body">
              <div className="cl-label-row"><label className="cl-label" htmlFor="repo-select">Repository</label><button onClick={loadRepos} className="cl-link">Refresh list</button></div>
              <select id="repo-select" value={repo} onChange={e=>setRepo(e.target.value)} className="cl-select">{repos.map(r=><option key={r.id} value={r.full_name}>{r.private?'🔒 ':''}{r.full_name}{r.language?` · ${r.language}`:''}</option>)}</select>
              <p className="cl-hint">Connected as @{user.github_login} · {repos.length} repositories available</p>
            </div>
            :<div className="cl-inline-status">No repositories were returned by GitHub. <button onClick={loadRepos} className="cl-link">Try again</button></div>}
          </div>}

          {tab==='pull-request'&&<div className="cl-source">
            <div className="cl-source-head">
              <span className="cl-source-icon"><GitPullRequest size={17}/></span>
              <div><h3>Review a pull request</h3><p>Findings map to added lines. Optionally post them as inline GitHub review comments.</p></div>
            </div>
            {!user.github_login?<div className="cl-source-body">
              <button onClick={connectGithub} className="key key-primary"><GithubIcon size={14}/> Connect GitHub to continue</button>
            </div>
            :loadingRepos?<div className="cl-inline-status"><Loader2 size={14} className="spin"/> Loading repositories…</div>
            :!repos.length?<div className="cl-inline-status">No repositories found. <button onClick={loadRepos} className="cl-link">Try again</button></div>
            :<div className="cl-source-body">
              <label className="cl-field"><span>Repository</span><select value={repo} onChange={e=>setRepo(e.target.value)} className="cl-select">{repos.map(r=><option key={r.id} value={r.full_name}>{r.private?'🔒 ':''}{r.full_name}</option>)}</select></label>
              <label className="cl-field"><span>Pull request number</span><input value={prNumber} onChange={e=>setPrNumber(e.target.value.replace(/\D/g,''))} placeholder="42" inputMode="numeric" className="cl-input"/></label>
              <label className="cl-check"><input type="checkbox" checked={postComments} onChange={e=>setPostComments(e.target.checked)}/> Post findings as inline PR comments</label>
            </div>}
          </div>}

          {tab==='history'&&<div className="cl-history">
            {jobsList.length>0&&<div className="cl-jobs">
              <div className="cl-label-caps">Background jobs</div>
              {jobsList.map(item=><div key={item.id} className="cl-job-row"><span>{item.id.slice(0,10)} · {item.kind}</span><span className={item.status==='failed'?'cl-error-text':item.status==='completed'?'cl-posted':'cl-job-running'}>{item.status}</span></div>)}
            </div>}
            {history.length===0?<div className="cl-empty-inline">No reviews yet. Run your first analysis.</div>:history.map(item=><button key={item.id} onClick={()=>openReview(item.id)} className="cl-history-row">
              <div className="cl-history-main">
                <span className="cl-history-icon"><FileCode2 size={15}/></span>
                <div><div className="cl-history-title">{item.title}</div><div className="cl-history-meta">{item.source} · {new Date(item.created_at).toLocaleString()}</div></div>
              </div>
              <div className="cl-history-score">{item.score}<ChevronRight size={14}/></div>
            </button>)}
          </div>}

          {tab!=='history'&&<>
            <div className="cl-options">
              <label className="cl-check"><input type="checkbox" checked={useAi} onChange={e=>setUseAi(e.target.checked)}/><span>AI-assisted review <span className="cl-hint">(optional API key)</span></span></label>
              {tab!=='code'&&<label className="cl-check"><input type="checkbox" checked={background} onChange={e=>setBackground(e.target.checked)}/> Run in background</label>}
              <span className="cl-secure"><LockKeyhole size={11}/> Submitted code is not executed</span>
            </div>
            <button disabled={loading||(tab==='code'?!code.trim()||length>limit:tab==='pull-request'?!repo||!prNumber:!repo)} onClick={run} className="key key-primary key-block cl-run">
              {loading?<><Loader2 size={16} className="spin"/> Analyzing code…</>:<><Zap size={16}/> {background&&tab!=='code'?'Queue background review':'Run code review'}</>}
            </button>
            {error&&<div className="cl-error">{error}</div>}
          </>}
        </section>

        <section className="cut cl-panel cl-insights">
          <div className="cl-panel-head">
            <div><h2>Review insights</h2><p>Score, findings and recommended fixes.</p></div>
          </div>

          {job&&<div className="cl-job">
            <div className="cl-job-top"><span>{job.status==='failed'?'Job failed':job.status==='completed'?'Job completed':`Job ${job.status}`}</span><span className="cl-mono">{job.id.slice(0,12)}</span></div>
            {job.error&&<p className="cl-error-text">{job.error}</p>}
            {!job.error&&job.status!=='completed'&&<p className="cl-job-note">Worker is scanning the repository. This page updates automatically.</p>}
          </div>}

          {!result?<div className="cl-empty">
            <div className="cl-empty-score"><span>—</span><small>Score</small></div>
            <h3>No review yet</h3>
            <p>Run a review to see the health score, severity counts and a fix for every finding.</p>
            <div className="cl-empty-legend">
              <span><i className="sev-dot critical"/>Critical</span>
              <span><i className="sev-dot high"/>High</span>
              <span><i className="sev-dot medium"/>Medium</span>
              <span><i className="sev-dot low"/>Low</span>
            </div>
          </div>:<>
            <div className="cl-score">
              <div className="cl-score-ring" style={{'--score':`${result.score*3.6}deg`} as CSSProperties}><div className="cl-score-inner"><b>{result.score}</b><span>Score</span></div></div>
              <div className="cl-score-copy">
                <h3>{result.score>=85?'Looking good':result.score>=60?'Needs attention':'High risk detected'}</h3>
                <p>{result.summary}</p>
                <div className="cl-score-meta">
                  <span>Review #{result.id}</span>
                  {result.pull_request&&<a href={result.pull_request.url} target="_blank" rel="noreferrer">PR #{result.pull_request.number} · {result.pull_request.repository} <ArrowUpRight size={11}/></a>}
                  {result.posted_comments&&<span className={result.posted_comments.error?'cl-error-text':'cl-posted'}>{result.posted_comments.error?`Could not post comments: ${result.posted_comments.error}`:`Posted ${result.posted_comments.posted} inline comment(s)`}</span>}
                </div>
              </div>
            </div>

            {result.diff_files?.length?<div className="cl-diffs">{result.diff_files.map(file=><DiffFileView key={file.path} file={file}/>)}</div>:null}

            <div className="cl-sev-grid">
              {(['critical','high','medium','low'] as const).map(s=><button key={s} onClick={()=>setSelected(selected===s?'all':s)} className={`cl-sev${selected===s?' is-active':''}`}>
                <span className={`cl-sev-count ${s}`}>{count(s)}</span>
                <span className="cl-sev-label">{s}</span>
              </button>)}
            </div>

            <div className="cl-findings-head"><h3>Findings <span>{visible.length}</span></h3><button onClick={()=>setSelected('all')} className="cl-link">Show all</button></div>
            <div className="cl-findings">{visible.length===0?<div className="cl-empty-inline">No findings in this category.</div>:visible.map(f=><FindingCard key={f.id} finding={f}/>)}</div>
          </>}
        </section>
      </div>

      <footer className="cl-footer"><span>CodeLens · Built for developers who care about code quality.</span><span>Static analysis is heuristic and does not replace human review or security testing.</span></footer>
    </div>
  </main>;
}

function Tab({active,onClick,icon,children}:{active:boolean;onClick:()=>void;icon:ReactNode;children:ReactNode}){return <button type="button" role="tab" aria-selected={active} onClick={onClick} className={`tab${active?' is-active':''}`}>{icon}{children}</button>}

function DiffFileView({file}:{file:DiffFile}){
  const byLine = new Map<number,Finding[]>();
  file.findings.forEach(finding=>{ if(finding.line){ const list=byLine.get(finding.line)||[]; list.push(finding); byLine.set(finding.line,list); } });
  return <div className="cl-diff">
    <div className="cl-diff-head"><span className="cl-diff-path">{file.path}</span><span className="cl-diff-stat"><span className="is-add">+{file.additions}</span><span className="is-del">−{file.deletions}</span></span></div>
    <div className="cl-diff-body">{file.patch.split('\n').map((text,index)=>{
      const newLine = file.line_map[String(index+1)];
      const notes = newLine ? byLine.get(newLine)||[] : [];
      const tone = text.startsWith('+')?'is-add':text.startsWith('-')?'is-del':'is-context';
      return <div key={index} className={`cl-diff-line ${tone}`}>
        <div className="cl-diff-row"><span className="cl-diff-num">{newLine||''}</span><span className="cl-diff-text">{text}</span></div>
        {notes.map(note=><div key={note.id} className="cl-note"><b>{note.severity}</b>{note.title}</div>)}
      </div>;
    })}</div>
  </div>
}

function FindingCard({finding:f}:{finding:Finding}){return <article className="cl-finding">
  <div className="cl-finding-head"><h4>{f.title}</h4><span className={severityClass(f.severity)}>{f.severity}</span></div>
  <div className="cl-finding-meta"><span>{f.category}</span>{f.line&&<span>Line {f.line}</span>}{f.file&&<span>{f.file}</span>}</div>
  <p className="cl-finding-desc">{f.description}</p>
  {f.snippet&&<pre className="cl-snippet">{f.snippet}</pre>}
  <div className="cl-reco"><div className="cl-reco-label"><CheckCircle2 size={11}/> Recommendation</div><p>{f.recommendation}</p></div>
</article>}
