import { useEffect, useState } from 'react'
import world from './world.json'

// Captured text is only ever rendered as {text}. Never use dangerouslySetInnerHTML,
// and never turn a captured value into a link.

const num = n => Number(n).toLocaleString()
const clock = t => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const when = t => new Date(t).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
const NAMES = { ssh: 'SSH', telnet: 'Telnet' }

function ago(t) {
  if (!t) return 'Never'
  const s = Math.max(0, Math.round((Date.now() - new Date(t)) / 1000))
  return s < 90 ? `${s} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} days ago`
}

function duration(a, b) {
  if (!b) return 'no end recorded'
  const s = Math.max(0, Math.round((new Date(b) - new Date(a)) / 1000))
  return s < 60 ? `lasted ${s} s` : `lasted ${Math.floor(s / 60)} min ${s % 60} s`
}

function useData(url, every) {
  const [result, setResult] = useState({})
  useEffect(() => {
    if (!url) return
    let live = true
    const load = () => fetch(url)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(data => live && setResult({ url, data }))
      .catch(error => live && setResult(old => ({ ...old, url, error })))
    load()
    const timer = every && setInterval(load, every)
    return () => { live = false; clearInterval(timer) }
  }, [url, every])
  return result.url === url ? result : {}
}

function Choice({ label, options, value, onChange }) {
  return <div className="choice" role="group" aria-label={label}>
    {options.map(([id, text]) => <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>{text}</button>)}
  </div>
}

const HEX = 'M22 2 42 13.5v23L22 48 2 36.5v-23z'
const ALERT = 'M22 13v14M22 35v.5'
const Hex = ({ className, icon, size = 46 }) => <svg className={`hex ${className}`} width={size} height={size * 50 / 44} viewBox="0 0 44 50" aria-hidden="true">
  <path d={HEX} /><path d={icon} className="glyph" /></svg>

const STATUS = {
  contained: ['m13 25.5 6.5 6.5L31.5 19', 'Contained', 'No outbound connection has left the sensor'],
  unknown: ['M16 19.5a6 6 0 1 1 8.5 5.5c-1.8.9-2.5 1.8-2.5 3.5M22 35.5v.3', 'Not confirmed', 'Recent evidence is missing, so assume nothing'],
  breach: [ALERT, 'Outbound traffic seen', 'Stop the sensor in the AWS console now'],
}

const Fact = ({ label, value, note }) => <div><dt className="small">{label}</dt><dd className="fact">{value}</dd><dd className="small">{note}</dd></div>

function Containment({ h }) {
  const [icon, title, text] = STATUS[h.status]
  return <section className={`panel containment ${h.status}`} aria-label="Containment">
    <div className="status"><Hex className={h.status} icon={icon} /><div><h2>{title}</h2><div className="muted">{text}</div></div></div>
    <dl className="facts">
      <Fact label="Outbound allowed" value={h.egress_connected ? num(h.outbound_allowed) : 'No data'} note="Should always be 0" />
      <Fact label="Outbound blocked" value={h.egress_connected ? num(h.outbound_blocked_24h) : 'No data'} note="AWS flow logs, 24 h" />
      <Fact label="Last log pull" value={ago(h.last_pull)} note="Due every minute" />
      <Fact label="Sensor age" value={h.uptime_s == null ? 'Unknown' : `${Math.floor(h.uptime_s / 86400)} days`} note="Rebuild every 7 days" />
      <Fact label="Log disk used" value={h.disk_used_pct == null ? 'Unknown' : `${h.disk_used_pct}%`} note="Warns at 70%" />
      <Fact label="Bad log lines" value={num(h.rejected)} note="Refused by collector" />
    </dl>
  </section>
}

function niceMax(n) {
  const unit = 10 ** Math.floor(Math.log10(Math.max(n, 4)))
  return [1, 2, 4, 6, 8, 10].map(m => m * unit).find(m => m >= n)
}

function Chart({ buckets, service, range }) {
  const [hover, setHover] = useState(null)
  const [table, setTable] = useState(false)
  const hourly = range === '24h'
  const shown = ['ssh', 'telnet'].filter(s => service === 'all' || s === service)
  const total = b => shown.reduce((n, s) => n + b[s], 0)
  const name = b => (hourly ? clock(b.t) : `24 h from ${when(b.t)}`)
  const max = niceMax(Math.max(...buckets.map(total)))
  const b = hover === null ? null : buckets[hover]
  const place = b && (hover + 0.5) / buckets.length * 100
  return <section className="panel wide">
    <div className="row"><h2>{hourly ? 'Connections per hour' : 'Connections per day'}</h2>
      <div className="legend">{shown.map(s => <span key={s}><i className={s} />{NAMES[s]}</span>)}
        <button type="button" className="outline" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show table'}</button></div></div>
    {table
      ? <div className="scroll"><table><thead><tr><th>Time</th>{shown.map(s => <th key={s} className="n">{NAMES[s]}</th>)}</tr></thead>
        <tbody>{buckets.map(x => <tr key={x.t}><td>{name(x)}</td>{shown.map(s => <td key={s} className="n">{num(x[s])}</td>)}</tr>)}</tbody></table></div>
      : <div className="chart" role="img" aria-label="Connections over time. Use Show table for the numbers.">
        <div className="axis">{[1, 0.5, 0].map(f => <span key={f}>{num(f * max)}</span>)}</div>
        <div className="plot" onMouseLeave={() => setHover(null)}>
          {buckets.map((x, i) => <div key={x.t} className={`slot ${hover !== null && hover !== i ? 'dim' : ''}`} onMouseEnter={() => setHover(i)}>
            <div className="stack">{shown.map(s => x[s] > 0 && <div key={s} className={`bar ${s}`} style={{ height: `${x[s] / max * 100}%` }} />)}</div>
            {(!hourly || i % 4 === 0) && <span className="tick">{hourly ? new Date(x.t).toLocaleTimeString([], { hour: 'numeric' }) : new Date(x.t).toLocaleDateString([], { month: 'short', day: 'numeric' })}</span>}
          </div>)}
          {b && <div className="tip" style={{ left: `${place}%`, transform: `translateX(-${place}%)` }}><strong>{name(b)}</strong><br />{shown.map(s => `${num(b[s])} ${NAMES[s]}`).join(', ')}</div>}
        </div>
      </div>}
  </section>
}

const regionNames = new Intl.DisplayNames(undefined, { type: 'region' })
const country = code => (code ? regionNames.of(code) : 'Unknown')

const hexagon = (x, y, r) => `M${x} ${y - r}l${r * 0.866} ${r / 2}v${r}l${-r * 0.866} ${r / 2}l${-r * 0.866} ${-r / 2}v${-r}z`
const LAND = world.rows.flatMap((row, i) => [...row].map((on, j) => (on === '1'
  ? hexagon((world.cell * (j + (i % 2 ? 1 : 0.5))).toFixed(1), +(5 + i * world.cell / Math.sqrt(3) * 1.5).toFixed(1), 4.5) : ''))).join('')
const [SX, SY] = world.sensor

function flight([x, y]) {
  const lift = Math.min(110, 18 + Math.hypot(x - SX, y - SY) * 0.24)
  return `M${x} ${y}Q${(x + SX) / 2} ${Math.max(-30, (y + SY) / 2 - lift)} ${SX} ${SY}`
}

const stillness = window.matchMedia('(prefers-reduced-motion: reduce)')
function useStill() {
  const [still, setStill] = useState(stillness.matches)
  useEffect(() => {
    const update = () => setStill(stillness.matches)
    stillness.addEventListener('change', update)
    return () => stillness.removeEventListener('change', update)
  }, [])
  return still
}

// Logs arrive once a minute, so this replays the newest connections instead of claiming to be live.
function Replay({ sessions, children }) {
  const still = useStill()
  const [playing, setPlaying] = useState(true)
  const [tick, setTick] = useState(0)
  const moving = playing && !still && sessions.length > 0
  useEffect(() => {
    if (!moving) return
    const timer = setInterval(() => setTick(t => t + 1), 1500)
    return () => clearInterval(timer)
  }, [moving])
  const n = sessions.length
  const at = n ? tick % n : 0
  const recent = i => moving && (at - i + n) % n < (n > 2 ? 2 : 1)
  const now = sessions[at]
  const arcs = sessions.map((s, i) => world.points[s.country] && <g key={`${s.sensor}/${s.session}`} className={recent(i) ? 'go' : ''}>
    <path d={flight(world.points[s.country])} className="arc" /><path d={flight(world.points[s.country])} pathLength="1" className="comet" />
    <circle cx={world.points[s.country][0]} cy={world.points[s.country][1]} r="11" className="ring" /></g>)
  return <>
    {children(arcs)}
    <div className="replay">
      {now ? <><span className="signal">{moving ? 'Replaying latest' : 'Latest'}</span><span>{when(now.started)}</span><span className="mono">{now.src_ip}</span><span>{country(now.country)}</span><span>{NAMES[now.protocol]}</span>
        <span className="mono clip">{now.login ?? 'No login tried'}</span><span className="muted">{now.outcome}</span></> : <span className="muted">No connections yet.</span>}
      {n > 0 && !still && <button type="button" className="outline" onClick={() => setPlaying(!playing)}>{playing ? 'Pause motion' : 'Play motion'}</button>}
    </div>
  </>
}

function AttackMap({ rows, sessions, totals }) {
  const [hover, setHover] = useState(null)
  const total = rows.reduce((n, r) => n + r.n, 0)
  const known = rows.filter(r => r.code)
  const max = Math.max(1, ...known.map(r => r.n))
  const say = r => `${country(r.code)}: ${num(r.n)} connections from ${num(r.sources)} ${r.sources === 1 ? 'address' : 'addresses'}`
  const missing = known.filter(r => !world.points[r.code])
  return <section className="panel flush">
    <div className="map-row">
      <div className="map-main">
        <div><h2>Where connections come from</h2><div className="muted" aria-live="polite">{hover ? say(hover) : 'Bigger hexagon, more connections. Point at one for numbers.'}</div></div>
        <Replay sessions={sessions}>{arcs => <svg className="map" viewBox={`0 0 ${world.width} ${world.height}`} role="img" aria-label="World map of connections by country. The list beside it has the numbers." onMouseLeave={() => setHover(null)}>
          <defs>
            <pattern id="comb" width="9" height="15.588" patternUnits="userSpaceOnUse"><path d="M4.5 0v5.196M4.5 5.196 0 7.794M4.5 5.196 9 7.794M0 7.794v5.196M9 7.794v5.196M0 12.99l4.5 2.598L9 12.99" className="comb" /></pattern>
            <radialGradient id="fade"><stop offset="0" stopColor="#fff" stopOpacity=".75" /><stop offset=".45" stopColor="#fff" stopOpacity=".22" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></radialGradient>
            <radialGradient id="glow"><stop offset="0" stopColor="#ffb52e" stopOpacity=".3" /><stop offset="1" stopColor="#ffb52e" stopOpacity="0" /></radialGradient>
            <mask id="near"><circle cx={SX} cy={SY} r="250" fill="url(#fade)" /></mask>
          </defs>
          <path d={LAND} className="land" />
          <rect width={world.width} height={world.height} fill="url(#comb)" mask="url(#near)" />
          <circle cx={SX} cy={SY} r="120" fill="url(#glow)" />
          {arcs}
          {known.filter(r => world.points[r.code]).map(r => <path key={r.code} d={hexagon(...world.points[r.code], 4 + 19 * Math.sqrt(r.n / max))} className={`origin ${hover?.code === r.code ? 'on' : ''}`} onMouseEnter={() => setHover(r)} />)}
          <path d={hexagon(SX, SY, 17)} className="core" />
          <path d={hexagon(SX, SY, 12)} className="sensor" />
          <path d={`m${SX - 4.5} ${SY - 3.5} 3.5 3.5-3.5 3.5M${SX + 1} ${SY + 4}h4`} className="prompt" />
        </svg>}</Replay>
        <div className="small">The amber hexagon is the sensor, drawn in Virginia (AWS us-east-1). Countries show where the connecting address is registered or hosted. The attacker may be somewhere else, using a hijacked computer or a VPN.{missing.length > 0 && ` Listed but too small to draw: ${missing.map(r => country(r.code)).join(', ')}.`}</div>
      </div>
      <div className="map-list">
        {total === 0 && <p className="muted">No connections yet.</p>}
        {total > 0 && known.length === 0 && <p className="muted">No location data yet. Run collector/update-geo.sh on the monitoring server.</p>}
        {total > 0 && known.length > 0 && <div className="scroll"><table><thead><tr><th>Country</th><th className="n">Connections</th><th className="n">Share</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.code ?? '-'} className={hover && hover.code === r.code ? 'current' : ''} onMouseEnter={() => setHover(r.code ? r : null)} onMouseLeave={() => setHover(null)}><td>{country(r.code)}</td><td className="n">{num(r.n)}</td><td className="n">{r.n / total < 0.01 ? '<1' : Math.round(r.n / total * 100)}%</td></tr>)}</tbody></table></div>}
      </div>
    </div>
    <dl className="totals" aria-label="Activity totals">
      {[['Connections', 'connections', 'All attempts, including scans'], ['Unique sources', 'sources', 'Distinct IP addresses'], ['Fake logins accepted', 'logins', 'Let in on purpose'], ['Sessions with commands', 'command_sessions', 'Typed or ran a script'], ['Files captured', 'files', 'Distinct files, never run']]
        .map(([label, key, note]) => <div key={key}><dt className="muted">{label}</dt><dd className="total">{num(totals[key])}</dd><dd className="small">{note}</dd></div>)}
    </dl>
  </section>
}

function Alerts({ items }) {
  const label = { critical: 'Critical', warning: 'Warning' }
  return <section className="panel side"><h2>Needs a look</h2>
    {items.length === 0 && <p className="muted">Nothing right now.</p>}
    <ul className="alerts">{items.map(a => <li key={a.title}><Hex className={a.level} icon={ALERT} size={24} />
      <div><strong>{label[a.level]}: {a.title}</strong><div className="muted">{a.detail}</div>{a.at && <div className="small">{when(a.at)}</div>}</div></li>)}</ul>
  </section>
}

// What people typed stands out. Everything else is a note from the sensor.
const tone = text => (text.startsWith('$ ') ? 'typed' : /^\[(connected|disconnected|client)/.test(text) ? 'quiet' : '')

function Sessions({ list, error }) {
  const [picked, setPicked] = useState(null)
  const id = s => `${encodeURIComponent(s.sensor)}/${encodeURIComponent(s.session)}`
  const current = list?.find(s => id(s) === picked) ?? list?.[0]
  const { data: lines } = useData(current && `/api/sessions/${id(current)}`, 30000)
  return <div className="columns">
    <section className="panel wide"><h2>Latest sessions</h2>
      {error && <p role="alert">Couldn't load sessions.</p>}
      {list?.length === 0 && <p className="muted">No sessions yet.</p>}
      {list?.length > 0 && <div className="scroll"><table><thead><tr><th>Time</th><th>Source</th><th>Country</th><th>Service</th><th>Login tried</th><th>What happened</th><th><span className="hidden">Open</span></th></tr></thead>
        <tbody>{list.map(s => <tr key={id(s)} className={s === current ? 'current' : ''}><td>{when(s.started)}</td><td className="mono">{s.src_ip}</td><td>{country(s.country)}</td><td>{NAMES[s.protocol]}</td><td className="mono clip">{s.login ?? 'None'}</td><td>{s.outcome}</td>
          <td><button type="button" className="link" aria-pressed={s === current} aria-label={`View session from ${s.src_ip} at ${when(s.started)}`} onClick={() => setPicked(id(s))}>{s === current ? 'Viewing' : 'View'}</button></td></tr>)}</tbody></table></div>}
    </section>
    <section className="panel side"><h2>Session transcript</h2>
      {current && <><div className="muted">{NAMES[current.protocol]} from <span className="mono">{current.src_ip}</span>{current.country && ` (${country(current.country)})`}, {duration(current.started, current.ended)}</div>
        <div className="transcript mono">{lines?.map((l, i) => <div key={i} className={tone(l.text)}>{l.text}</div>)}</div></>}
      <div className="small">Shown as plain text. Links are altered so they can't be opened by accident.</div>
    </section>
  </div>
}

function Top({ title, note, rows, mono }) {
  const max = Math.max(1, ...rows.map(r => r.n))
  return <section className="panel"><h2>{title}</h2><div className="small">{note}</div>
    {rows.length === 0 && <p className="muted">Nothing yet.</p>}
    {rows.map(r => <div key={r.name} className="top"><div className="row"><span className={mono ? 'mono' : ''}>{r.name}</span><span>{num(r.n)}</span></div>
      <div className="meter"><div style={{ width: `${r.n / max * 100}%` }} /></div></div>)}
  </section>
}

export default function App() {
  const [range, setRange] = useState('24h')
  const [service, setService] = useState('all')
  const { data: d, error } = useData(`/api/overview?range=${range}&service=${service}`, 30000)
  const { data: sessions, error: sessionsError } = useData(`/api/sessions?service=${service}`, 30000)
  return <main>
    <header className="row"><div className="brand"><svg width="44" height="50" viewBox="0 0 44 50" aria-hidden="true"><path d={HEX} className="sensor" /><path d="m13 18 7 7-7 7M23 33h9" className="prompt" /></svg>
      <div><h1>Winnie The Pooh</h1><div className="muted">Honeypot overview</div></div></div><div className="controls">
      <Choice label="Service" value={service} onChange={setService} options={[['all', 'All'], ['ssh', 'SSH'], ['telnet', 'Telnet']]} />
      <Choice label="Time range" value={range} onChange={setRange} options={[['24h', '24 hours'], ['7d', '7 days']]} /></div></header>
    {error && <p className="panel" role="alert">Couldn't refresh the dashboard ({error.message}). {d ? 'The numbers below may be out of date.' : ''}</p>}
    {!d && !error && <p className="muted">Loading…</p>}
    {d && <>
      <Containment h={d.health} />
      <AttackMap rows={d.countries} sessions={sessions?.slice(0, 12) ?? []} totals={d.totals} />
      <div className="columns"><Chart buckets={d.buckets} service={service} range={range} /><Alerts items={d.alerts} /></div>
    </>}
    <Sessions list={sessions} error={sessionsError} />
    {d && <div className="lists">
      <Top title="Logins tried most" note="Username / password" rows={d.logins} mono />
      <Top title="Commands run most" note="Exactly as typed" rows={d.commands} mono />
      <Top title="What sessions did" note="Each session counts once, under its most serious action" rows={d.outcomes} />
    </div>}
    <footer className="small">This page only reads. It has no button that can reach or change the sensor.</footer>
  </main>
}
