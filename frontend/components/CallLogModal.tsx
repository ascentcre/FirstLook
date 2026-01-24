'use client'

import { useState } from 'react'
import type { CallLogModalProps, CallOutcome, CallOutcomeOption, CallLogRequest } from '@/types'

const OUTCOMES: CallOutcomeOption[] = [
  { value: 'no_answer', label: 'No Answer' },
  { value: 'voicemail', label: 'Voicemail' },
  { value: 'wrong_number', label: 'Wrong Number' },
  { value: 'not_interested', label: 'Not Interested' },
  { value: 'already_has_space', label: 'Already Has Space' },
  { value: 'too_early', label: 'Too Early' },
  { value: 'interested', label: 'Interested' },
  { value: 'meeting_scheduled', label: 'Meeting Scheduled' },
]

export default function CallLogModal({ lead, onClose, onSaved, apiUrl }: CallLogModalProps) {
  const [outcome, setOutcome] = useState<CallOutcome | ''>('')
  const [notes, setNotes] = useState<string>('')
  const [decisionMakerName, setDecisionMakerName] = useState<string>('')
  const [decisionMakerTitle, setDecisionMakerTitle] = useState<string>('')
  const [phoneFound, setPhoneFound] = useState<string>('')
  const [emailFound, setEmailFound] = useState<string>('')
  const [spaceNeedSf, setSpaceNeedSf] = useState<string>('')
  const [targetSubmarket, setTargetSubmarket] = useState<string>('')
  const [timeline, setTimeline] = useState<string>('')
  const [objection, setObjection] = useState<string>('')
  const [wouldCallAgain, setWouldCallAgain] = useState<boolean | null>(null)
  const [leadQualityActual, setLeadQualityActual] = useState<string>('')
  const [saving, setSaving] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    if (!outcome) {
      setError('Please select an outcome')
      return
    }

    setSaving(true)
    setError(null)

    try {
      const requestData: CallLogRequest = {
        taxpayer_number: lead.taxpayer_number,
        outcome,
        notes: notes || null,
        decision_maker_name: decisionMakerName || null,
        decision_maker_title: decisionMakerTitle || null,
        phone_found: phoneFound || null,
        email_found: emailFound || null,
        space_need_sf: spaceNeedSf ? parseInt(spaceNeedSf, 10) : null,
        target_submarket: targetSubmarket || null,
        timeline: timeline || null,
        objection: objection || null,
        would_call_again: wouldCallAgain,
        lead_quality_actual: leadQualityActual ? parseInt(leadQualityActual, 10) : null,
      }

      const response = await fetch(`${apiUrl}/api/call-log`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(requestData),
      })

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ detail: 'Failed to log call' }))
        throw new Error(errorData.detail || `Server error: ${response.status}`)
      }

      onSaved()
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unknown error occurred'
      setError(message)
      console.error('Error logging call:', err)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div style={{
      position: 'fixed',
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      backgroundColor: 'rgba(0, 0, 0, 0.5)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      zIndex: 1000,
      padding: '1rem'
    }}>
      <div style={{
        backgroundColor: 'white',
        borderRadius: '8px',
        maxWidth: '600px',
        width: '100%',
        maxHeight: '90vh',
        overflow: 'auto',
        boxShadow: '0 4px 6px rgba(0, 0, 0, 0.1)'
      }}>
        <div style={{
          padding: '1.5rem',
          borderBottom: '1px solid #e0e0e0',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center'
        }}>
          <h2 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 600 }}>
            LOG CALL: {lead.taxpayer_name}
          </h2>
          <button
            onClick={onClose}
            style={{
              background: 'none',
              border: 'none',
              fontSize: '1.5rem',
              cursor: 'pointer',
              color: '#666'
            }}
          >
            ×
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ padding: '1.5rem' }}>
          {error && (
            <div style={{
              backgroundColor: '#fee2e2',
              border: '1px solid #ef4444',
              borderRadius: '4px',
              padding: '0.75rem',
              marginBottom: '1rem',
              color: '#dc2626',
              fontSize: '0.875rem'
            }}>
              {error}
            </div>
          )}

          <div style={{ marginBottom: '1.5rem' }}>
            <label style={{
              display: 'block',
              marginBottom: '0.5rem',
              fontWeight: 600,
              fontSize: '0.875rem'
            }}>
              Outcome: *
            </label>
            <div style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(3, 1fr)',
              gap: '0.5rem'
            }}>
              {OUTCOMES.map((opt) => (
                <label
                  key={opt.value}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                    cursor: 'pointer',
                    padding: '0.5rem',
                    border: outcome === opt.value ? '2px solid #0070f3' : '1px solid #e0e0e0',
                    borderRadius: '4px'
                  }}
                >
                  <input
                    type="radio"
                    name="outcome"
                    value={opt.value}
                    checked={outcome === opt.value}
                    onChange={(e) => setOutcome(e.target.value)}
                    style={{ cursor: 'pointer' }}
                  />
                  <span style={{ fontSize: '0.875rem' }}>{opt.label}</span>
                </label>
              ))}
            </div>
          </div>

          <div style={{ marginBottom: '1.5rem' }}>
            <label style={{
              display: 'block',
              marginBottom: '0.5rem',
              fontWeight: 600,
              fontSize: '0.875rem'
            }}>
              Contact Found:
            </label>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
              <input
                type="text"
                placeholder="Name"
                value={decisionMakerName}
                onChange={(e) => setDecisionMakerName(e.target.value)}
                style={{
                  padding: '0.5rem',
                  border: '1px solid #e0e0e0',
                  borderRadius: '4px'
                }}
              />
              <input
                type="text"
                placeholder="Title"
                value={decisionMakerTitle}
                onChange={(e) => setDecisionMakerTitle(e.target.value)}
                style={{
                  padding: '0.5rem',
                  border: '1px solid #e0e0e0',
                  borderRadius: '4px'
                }}
              />
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
              <input
                type="text"
                placeholder="Phone"
                value={phoneFound}
                onChange={(e) => setPhoneFound(e.target.value)}
                style={{
                  padding: '0.5rem',
                  border: '1px solid #e0e0e0',
                  borderRadius: '4px'
                }}
              />
              <input
                type="email"
                placeholder="Email"
                value={emailFound}
                onChange={(e) => setEmailFound(e.target.value)}
                style={{
                  padding: '0.5rem',
                  border: '1px solid #e0e0e0',
                  borderRadius: '4px'
                }}
              />
            </div>
          </div>

          <div style={{ marginBottom: '1.5rem' }}>
            <label style={{
              display: 'block',
              marginBottom: '0.5rem',
              fontWeight: 600,
              fontSize: '0.875rem'
            }}>
              What did they say?
            </label>
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={4}
              style={{
                width: '100%',
                padding: '0.5rem',
                border: '1px solid #e0e0e0',
                borderRadius: '4px',
                fontFamily: 'inherit'
              }}
              placeholder="Looking for 2,500 SF in East Austin. Wants to open by March..."
            />
          </div>

          <div style={{ marginBottom: '1.5rem' }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
              <input
                type="number"
                placeholder="Space Need (SF)"
                value={spaceNeedSf}
                onChange={(e) => setSpaceNeedSf(e.target.value)}
                style={{
                  padding: '0.5rem',
                  border: '1px solid #e0e0e0',
                  borderRadius: '4px'
                }}
              />
              <input
                type="text"
                placeholder="Timeline"
                value={timeline}
                onChange={(e) => setTimeline(e.target.value)}
                style={{
                  padding: '0.5rem',
                  border: '1px solid #e0e0e0',
                  borderRadius: '4px'
                }}
              />
            </div>
            <input
              type="text"
              placeholder="Target Area/Submarket"
              value={targetSubmarket}
              onChange={(e) => setTargetSubmarket(e.target.value)}
              style={{
                width: '100%',
                padding: '0.5rem',
                border: '1px solid #e0e0e0',
                borderRadius: '4px',
                marginBottom: '1rem'
              }}
            />
            <input
              type="text"
              placeholder="Objection (if any)"
              value={objection}
              onChange={(e) => setObjection(e.target.value)}
              style={{
                width: '100%',
                padding: '0.5rem',
                border: '1px solid #e0e0e0',
                borderRadius: '4px'
              }}
            />
          </div>

          <div style={{ marginBottom: '1.5rem' }}>
            <label style={{
              display: 'block',
              marginBottom: '0.5rem',
              fontWeight: 600,
              fontSize: '0.875rem'
            }}>
              Would you call this lead again?
            </label>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <label style={{ cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <input
                  type="radio"
                  name="wouldCallAgain"
                  checked={wouldCallAgain === true}
                  onChange={() => setWouldCallAgain(true)}
                />
                Yes
              </label>
              <label style={{ cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <input
                  type="radio"
                  name="wouldCallAgain"
                  checked={wouldCallAgain === false}
                  onChange={() => setWouldCallAgain(false)}
                />
                No
              </label>
            </div>
          </div>

          <div style={{ marginBottom: '1.5rem' }}>
            <label style={{
              display: 'block',
              marginBottom: '0.5rem',
              fontWeight: 600,
              fontSize: '0.875rem'
            }}>
              Lead Quality (1-5):
            </label>
            <select
              value={leadQualityActual}
              onChange={(e) => setLeadQualityActual(e.target.value)}
              style={{
                padding: '0.5rem',
                border: '1px solid #e0e0e0',
                borderRadius: '4px',
                width: '100px'
              }}
            >
              <option value="">Select...</option>
              {[1, 2, 3, 4, 5].map(num => (
                <option key={num} value={num.toString()}>{num}</option>
              ))}
            </select>
          </div>

          <div style={{
            display: 'flex',
            justifyContent: 'flex-end',
            gap: '1rem',
            paddingTop: '1rem',
            borderTop: '1px solid #e0e0e0'
          }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: '0.75rem 1.5rem',
                backgroundColor: '#f5f5f5',
                color: '#333',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer'
              }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              style={{
                padding: '0.75rem 1.5rem',
                backgroundColor: saving ? '#999' : '#0070f3',
                color: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: saving ? 'not-allowed' : 'pointer'
              }}
            >
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
