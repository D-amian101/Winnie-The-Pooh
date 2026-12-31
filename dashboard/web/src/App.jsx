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

const STATUS = {
  contained: ['✓', 'Contained', 'No outbound connection has left the sensor'],
  unknown: ['?', 'Not confirmed', 'Recent evidence is missing, so assume nothing'],
  breach: ['!', 'Outbound traffic seen', 'Stop the sensor in the AWS console now'],
}

function Containment({ h }) {
  const [icon, title, text] = STATUS[h.status]
  const Fact = ({ label, value, note }) => <div><div className="small">{label}</div><div className="fact">{value}</div><div className="small">{note}</div></div>
  return <section className={`panel containment ${h.status}`} aria-label="Containment">
    <div className="status"><span className="badge" aria-hidden="true">{icon}</span><div><h2>{title}</h2><div className="muted">{text}</div></div></div>
    <div className="facts">
      <Fact label="Outbound allowed" value={h.egress_connected ? num(h.outbound_allowed) : 'No data'} note="Should always be 0" />
      <Fact label="Outbound blocked, 24 h" value={h.egress_connected ? num(h.outbound_blocked_24h) : 'No data'} note="From AWS flow logs" />
      <Fact label="Last log pull" value={ago(h.last_pull)} note="Expected every minute" />
      <Fact label="Sensor age" value={h.uptime_s == null ? 'Unknown' : `${Math.floor(h.uptime_s / 86400)} days`} note="Rebuild every 7 days" />
      <Fact label="Log disk used" value={h.disk_used_pct == null ? 'Unknown' : `${h.disk_used_pct}%`} note="Warns at 70%" />
      <Fact label="Bad log lines" value={num(h.rejected)} note="Refused by the collector" />
    </div>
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
  const W = 720, H = 240, slot = W / buckets.length, bar = Math.min(24, slot - 6)
  return <section className="panel wide">
    <div className="row"><div><h2>{hourly ? 'Connections per hour' : 'Connections per day'}</h2>
      <div className="muted" aria-live="polite">{b ? `${name(b)}: ${shown.map(s => `${num(b[s])} ${NAMES[s]}`).join(', ')}` : 'Point at a bar for exact numbers'}</div></div>
      <div className="legend">{shown.map(s => <span key={s}><i className={s} />{NAMES[s]}</span>)}
        <button type="button" className="outline" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show table'}</button></div></div>
    {table
      ? <div className="scroll"><table><thead><tr><th>Time</th>{shown.map(s => <th key={s} className="n">{NAMES[s]}</th>)}</tr></thead>
        <tbody>{buckets.map(x => <tr key={x.t}><td>{name(x)}</td>{shown.map(s => <td key={s} className="n">{num(x[s])}</td>)}</tr>)}</tbody></table></div>
      : <svg className="chart" viewBox={`-52 -10 ${W + 56} ${H + 36}`} role="img" aria-label="Connections over time. Use Show table for the numbers." onMouseLeave={() => setHover(null)}>
        {[0, 0.5, 1].map(f => <g key={f}><line x1="0" x2={W} y1={H - f * H} y2={H - f * H} className="grid" /><text x="-8" y={H - f * H + 4} textAnchor="end">{num(f * max)}</text></g>)}
        {buckets.map((x, i) => {
          let y = H
          return <g key={x.t} onMouseEnter={() => setHover(i)}>
            <rect x={i * slot} y="0" width={slot} height={H} fill="transparent" />
            {shown.map(s => {
              const h = x[s] / max * H
              y -= h
              return h > 0 && <rect key={s} className={s} x={i * slot + (slot - bar) / 2} y={y} width={bar} height={Math.max(1, h - 2)} opacity={hover === null || hover === i ? 1 : 0.6} />
            })}
            {(!hourly || i % 4 === 0) && <text x={i * slot + slot / 2} y={H + 20} textAnchor="middle">{hourly ? clock(x.t) : new Date(x.t).toLocaleDateString([], { month: 'short', day: 'numeric' })}</text>}
          </g>
        })}
      </svg>}
  </section>
}

const regionNames = new Intl.DisplayNames(undefined, { type: 'region' })
const country = code => (code ? regionNames.of(code) : 'Unknown')

function AttackMap({ rows }) {
  const [hover, setHover] = useState(null)
  const total = rows.reduce((n, r) => n + r.n, 0)
  const known = rows.filter(r => r.code)
  const max = Math.max(1, ...known.map(r => r.n))
  const say = r => `${country(r.code)}: ${num(r.n)} connections from ${num(r.sources)} ${r.sources === 1 ? 'address' : 'addresses'}`
  const missing = known.filter(r => !world.points[r.code])
  return <section className="panel">
    <div><h2>Where connections come from</h2><div className="muted" aria-live="polite">{hover ? say(hover) : 'Bigger circle, more connections. Point at one for numbers.'}</div></div>
    <div className="map-row">
      <svg className="map" viewBox={`0 0 ${world.width} ${world.height}`} role="img" aria-label="World map of connections by country. The list beside it has the numbers." onMouseLeave={() => setHover(null)}>
        <path d={world.land} className="land" />
        {known.filter(r => world.points[r.code]).map(r => {
          const [x, y] = world.points[r.code]
          return <circle key={r.code} cx={x} cy={y} r={4 + 26 * Math.sqrt(r.n / max)} className={hover?.code === r.code ? 'on' : ''} onMouseEnter={() => setHover(r)} />
        })}
      </svg>
      <div className="map-list">
        {total === 0 && <p className="muted">No connections yet.</p>}
        {total > 0 && known.length === 0 && <p className="muted">No location data yet. Run collector/update-geo.sh on the monitoring server.</p>}
        {total > 0 && known.length > 0 && <div className="scroll"><table><thead><tr><th>Country</th><th className="n">Connections</th><th className="n">Share</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.code ?? '-'} onMouseEnter={() => r.code && setHover(r)}><td>{country(r.code)}</td><td className="n">{num(r.n)}</td><td className="n">{r.n / total < 0.01 ? '<1' : Math.round(r.n / total * 100)}%</td></tr>)}</tbody></table></div>}
      </div>
    </div>
    <div className="small">Shows where the connecting address is registered or hosted. The attacker may be somewhere else, using a hijacked computer or a VPN.{missing.length > 0 && ` Listed but too small to draw: ${missing.map(r => country(r.code)).join(', ')}.`}</div>
  </section>
}

function Alerts({ items }) {
  const label = { critical: 'Critical', warning: 'Warning' }
  return <section className="panel side"><h2>Needs a look</h2>
    {items.length === 0 && <p className="muted">Nothing right now.</p>}
    <ul className="alerts">{items.map(a => <li key={a.title}><span className={`mark ${a.level}`} aria-hidden="true">!</span>
      <div><strong>{label[a.level]}: {a.title}</strong><div className="muted">{a.detail}</div>{a.at && <div className="small">{when(a.at)}</div>}</div></li>)}</ul>
  </section>
}

function Sessions({ service }) {
  const { data: list, error } = useData(`/api/sessions?service=${service}`, 30000)
  const [picked, setPicked] = useState(null)
  const id = s => `${encodeURIComponent(s.sensor)}/${encodeURIComponent(s.session)}`
  const current = list?.find(s => id(s) === picked) ?? list?.[0]
  const { data: lines } = useData(current && `/api/sessions/${id(current)}`, 30000)
  return <div className="columns">
    <section className="panel wide"><h2>Latest sessions</h2>
      {error && <p role="alert">Couldn't load sessions.</p>}
      {list?.length === 0 && <p className="muted">No sessions yet.</p>}
      {list?.length > 0 && <div className="scroll"><table><thead><tr><th>Time</th><th>Source</th><th>Service</th><th>Login tried</th><th>What happened</th><th><span className="hidden">Open</span></th></tr></thead>
        <tbody>{list.map(s => <tr key={id(s)} className={s === current ? 'current' : ''}><td>{when(s.started)}</td><td className="mono">{s.src_ip}</td><td>{NAMES[s.protocol]}</td><td className="mono clip">{s.login ?? 'None'}</td><td>{s.outcome}</td>
          <td><button type="button" className="link" aria-pressed={s === current} aria-label={`View session from ${s.src_ip} at ${when(s.started)}`} onClick={() => setPicked(id(s))}>{s === current ? 'Viewing' : 'View'}</button></td></tr>)}</tbody></table></div>}
    </section>
    <section className="panel side"><h2>Session transcript</h2>
      {current && <><div className="muted">{NAMES[current.protocol]} from <span className="mono">{current.src_ip}</span>{current.country && ` (${country(current.country)})`}, {duration(current.started, current.ended)}</div>
        <div className="transcript mono">{lines?.map((l, i) => <div key={i}>{l.text}</div>)}</div></>}
      <div className="small">Shown as plain text. Links are altered so they can't be opened by accident.</div>
    </section>
  </div>
}

function Top({ title, note, rows, mono }) {
  const max = Math.max(1, ...rows.map(r => r.n))
  return <section className="panel"><h2>{title}</h2><div className="small">{note}</div>
    {rows.length === 0 && <p className="muted">Nothing yet.</p>}
    {rows.map(r => <div key={r.name} className="top"><div className="row"><span className={mono ? 'mono' : ''}>{r.name}</span><span>{num(r.n)}</span></div>
      <svg viewBox="0 0 100 2" preserveAspectRatio="none" aria-hidden="true"><rect className="ssh" width={r.n / max * 100} height="2" /></svg></div>)}
  </section>
}

export default function App() {
  const [range, setRange] = useState('24h')
  const [service, setService] = useState('all')
  const { data: d, error } = useData(`/api/overview?range=${range}&service=${service}`, 30000)
  return <main>
    <header className="row"><h1>Honeypot overview</h1><div className="controls">
      <Choice label="Service" value={service} onChange={setService} options={[['all', 'All'], ['ssh', 'SSH'], ['telnet', 'Telnet']]} />
      <Choice label="Time range" value={range} onChange={setRange} options={[['24h', '24 hours'], ['7d', '7 days']]} /></div></header>
    {error && <p className="panel" role="alert">Couldn't refresh the dashboard ({error.message}). {d ? 'The numbers below may be out of date.' : ''}</p>}
    {!d && !error && <p className="muted">Loading…</p>}
    {d && <>
      <Containment h={d.health} />
      <section className="totals" aria-label="Activity totals">
        {[['Connections', 'connections', 'All attempts, including scans'], ['Unique sources', 'sources', 'Distinct IP addresses'], ['Fake logins accepted', 'logins', 'Let in on purpose'], ['Sessions with commands', 'command_sessions', 'Typed or ran a script'], ['Files captured', 'files', 'Distinct files, never run']]
          .map(([label, key, note]) => <div className="panel" key={key}><div className="muted">{label}</div><div className="total">{num(d.totals[key])}</div><div className="small">{note}</div></div>)}
      </section>
      <div className="columns"><Chart buckets={d.buckets} service={service} range={range} /><Alerts items={d.alerts} /></div>
      <AttackMap rows={d.countries} />
    </>}
    <Sessions service={service} />
    {d && <div className="lists">
      <Top title="Logins tried most" note="Username / password" rows={d.logins} mono />
      <Top title="Commands run most" note="Exactly as typed" rows={d.commands} mono />
      <Top title="What sessions did" note="Each session counts once, under its most serious action" rows={d.outcomes} />
    </div>}
    <footer className="small">This page only reads. It has no button that can reach or change the sensor.</footer>
  </main>
}
