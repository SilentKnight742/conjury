/**
 * The live line (rules.md 8, motion.md 6): while the agent works and the
 * thread is closed, what it does and where. Not following, it names where
 * the agent is ("in Rust wrapper ›"). Following, the camera holds on each
 * lasting change; going to another canvas counts down 3 s with Cancel; any
 * input pauses Follow ("Follow paused · Resume"). Info cards (no agent) sit
 * in the same place.
 */
import { Link } from 'react-router'
import { SafeText } from '../ui/SafeText'

export type FollowState = 'off' | 'on' | 'paused'

export function LiveLine({
  doing,
  where,
  elsewhere,
  follow,
  countdown,
  onWhere,
  onFollow,
  onCancel,
}: {
  doing: string
  where: string
  /** The agent works on another canvas than this one. */
  elsewhere: boolean
  follow: FollowState
  /** Seconds left before Follow moves to the agent's canvas. */
  countdown: number | null
  onWhere: () => void
  onFollow: (on: boolean) => void
  onCancel: () => void
}) {
  return (
    <div className="cj-liveline" role="status" aria-live="polite">
      <span className="cj-agentdot" aria-hidden="true" />
      {countdown !== null ? (
        <>
          <span className="cj-live-text">
            Following to <strong><SafeText text={where} /></strong>…
          </span>
          <span className="cj-countdown" aria-label={`${countdown} seconds`}>
            <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
              <circle cx="11" cy="11" r="9" className="cj-cd-track" />
              <circle cx="11" cy="11" r="9" className="cj-cd-ring" />
            </svg>
            <span>{countdown}</span>
          </span>
          <button type="button" className="cj-btn is-small" onClick={onCancel}>
            Cancel
          </button>
        </>
      ) : follow === 'paused' ? (
        <>
          <span className="cj-live-text">
            Follow paused · Claude Code is{' '}
            <button type="button" className="cj-linkbtn" onClick={onWhere}>
              in <SafeText text={where} /> ›
            </button>
          </span>
          <button type="button" className="cj-btn is-small" onClick={() => onFollow(true)}>
            Resume
          </button>
        </>
      ) : (
        <>
          <span className="cj-live-text">
            <strong>Claude Code</strong> is <SafeText text={doing} />{' '}
            {elsewhere || follow === 'off' ? (
              <button type="button" className="cj-linkbtn" onClick={onWhere}>
                in <SafeText text={where} /> ›
              </button>
            ) : (
              <span className="cj-meta-left">here</span>
            )}
          </span>
          <button type="button" className={`cj-btn is-small${follow === 'on' ? ' is-ink' : ''}`} aria-pressed={follow === 'on'} onClick={() => onFollow(follow !== 'on')}>
            {follow === 'on' ? 'Following' : 'Follow'}
          </button>
        </>
      )}
    </div>
  )
}

export function InfoCard({ title, text, to, action }: { title: string; text: string; to?: string; action?: string }) {
  return (
    <div className="cj-liveline is-info" role="status">
      <span className="cj-status-dot is-none" aria-hidden="true" />
      <span className="cj-live-text">
        <strong>{title}</strong> · {text}
      </span>
      {to && (
        <Link to={to} className="cj-btn is-small">
          {action ?? 'Connect'}
        </Link>
      )}
    </div>
  )
}
