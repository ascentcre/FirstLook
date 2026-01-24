'use client'

import { useState, useEffect } from 'react'
import DailyCallList from '@/components/DailyCallList'
import CallLogModal from '@/components/CallLogModal'
import type { Lead, LeadsResponse, LeadStatus, LeadStatusInfo } from '@/types'

export default function Home() {
  const [leads, setLeads] = useState<Lead[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null)
  const [showModal, setShowModal] = useState(false)

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

  useEffect(() => {
    fetchLeads()
  }, [])

  const fetchLeads = async () => {
    setError(null)
    setLoading(true)

    try {
      const response = await fetch(`${API_URL}/api/leads`)

      if (!response.ok) {
        throw new Error(`API returned ${response.status}: ${response.statusText}`)
      }

      const data: LeadsResponse = await response.json()
      setLeads(data.leads || [])
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unknown error occurred'
      setError(`Failed to load leads: ${message}`)
      console.error('Error fetching leads:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleLogCall = (lead: Lead) => {
    setSelectedLead(lead)
    setShowModal(true)
  }

  const handleCallLogged = () => {
    setShowModal(false)
    setSelectedLead(null)
    // Refresh leads after logging (might remove the logged lead from list)
    fetchLeads()
  }

  const getStatusInfo = (status: string): LeadStatusInfo => {
    const statusMap: Record<string, LeadStatusInfo> = {
      golden_window: { icon: '🟢', label: 'GOLDEN WINDOW', color: '#16a34a' },
      expansion: { icon: '🚀', label: 'EXPANSION', color: '#2563eb' },
      rocket_ship: { icon: '📈', label: 'ROCKET SHIP', color: '#dc2626' },
      distressed: { icon: '⚠️', label: 'DISTRESSED', color: '#ea580c' },
      new_entrant: { icon: '🔵', label: 'NEW ENTRANT', color: '#0284c7' },
      owner_occupied: { icon: '🏢', label: 'OWNER-OCCUPIED', color: '#7c3aed' },
      home_based: { icon: '🏠', label: 'HOME-BASED', color: '#65a30d' },
      under_review: { icon: '🔍', label: 'UNDER REVIEW', color: '#64748b' },
      standard: { icon: '⚪', label: 'STANDARD', color: '#94a3b8' },
      stale: { icon: '⏸️', label: 'STALE', color: '#71717a' }
    }
    return statusMap[status.toLowerCase()] || { icon: '⚪', label: status.toUpperCase(), color: '#94a3b8' }
  }

  return (
    <div style={{ minHeight: '100vh', backgroundColor: '#f5f5f5' }}>
      <header style={{
        backgroundColor: 'white',
        borderBottom: '1px solid #e0e0e0',
        padding: '1rem 2rem',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center'
      }}>
        <h1 style={{ margin: 0, fontSize: '1.5rem', fontWeight: 600 }}>
          FirstLook
        </h1>
        <div>
          <button
            onClick={fetchLeads}
            style={{
              padding: '0.5rem 1rem',
              backgroundColor: '#0070f3',
              color: 'white',
              border: 'none',
              borderRadius: '4px',
              cursor: 'pointer',
              marginRight: '0.5rem'
            }}
          >
            Refresh
          </button>
          <a
            href="/stats"
            style={{
              padding: '0.5rem 1rem',
              backgroundColor: '#666',
              color: 'white',
              textDecoration: 'none',
              borderRadius: '4px',
              display: 'inline-block'
            }}
          >
            Stats
          </a>
        </div>
      </header>

      <main style={{ padding: '2rem', maxWidth: '1200px', margin: '0 auto' }}>
        <div style={{
          marginBottom: '1.5rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center'
        }}>
          <h2 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 600 }}>
            TODAY'S CALLS
          </h2>
          <div style={{ color: '#666', fontSize: '0.875rem' }}>
            {leads.length} leads · Sorted by score
          </div>
        </div>

        {error && (
          <div style={{
            backgroundColor: '#fee2e2',
            border: '1px solid #ef4444',
            borderRadius: '8px',
            padding: '1rem',
            marginBottom: '1rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center'
          }}>
            <div>
              <div style={{ fontWeight: 600, color: '#dc2626', marginBottom: '0.25rem' }}>
                Error Loading Leads
              </div>
              <div style={{ color: '#991b1b', fontSize: '0.875rem' }}>
                {error}
              </div>
            </div>
            <button
              onClick={fetchLeads}
              style={{
                padding: '0.5rem 1rem',
                backgroundColor: '#dc2626',
                color: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: 'pointer',
                fontSize: '0.875rem',
                fontWeight: 600
              }}
            >
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div style={{ textAlign: 'center', padding: '3rem' }}>
            <div style={{ fontSize: '1.5rem', marginBottom: '1rem' }}>⏳</div>
            <div style={{ color: '#666' }}>Loading leads...</div>
          </div>
        ) : leads.length === 0 && !error ? (
          <div style={{ textAlign: 'center', padding: '3rem', color: '#666' }}>
            No leads available. Make sure you've loaded data and refreshed the leads view.
          </div>
        ) : !error && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {leads.map((lead) => (
              <div
                key={lead.taxpayer_number}
                style={{
                  backgroundColor: 'white',
                  border: '1px solid #e0e0e0',
                  borderRadius: '8px',
                  padding: '1.5rem',
                  boxShadow: '0 1px 3px rgba(0,0,0,0.1)'
                }}
              >
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  marginBottom: '1rem'
                }}>
                  <div>
                    <div style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                      marginBottom: '0.5rem'
                    }}>
                      <span style={{ fontSize: '1.25rem' }}>
                        {getStatusInfo(lead.lead_status).icon}
                      </span>
                      <span style={{
                        fontSize: '0.75rem',
                        fontWeight: 600,
                        color: getStatusInfo(lead.lead_status).color,
                        textTransform: 'uppercase'
                      }}>
                        {getStatusInfo(lead.lead_status).label}
                      </span>
                      <span style={{
                        marginLeft: 'auto',
                        fontSize: '0.875rem',
                        fontWeight: 600,
                        color: '#0070f3'
                      }}>
                        Score: {lead.lead_score}
                      </span>
                    </div>
                    <h3 style={{
                      margin: '0.5rem 0',
                      fontSize: '1.125rem',
                      fontWeight: 600
                    }}>
                      {lead.taxpayer_name}
                    </h3>
                    <div style={{ color: '#666', fontSize: '0.875rem', marginTop: '0.25rem' }}>
                      {lead.naics_code && `${lead.naics_code} · `}
                      {lead.naics_description || 'Unknown business type'}
                    </div>
                    <div style={{ color: '#666', fontSize: '0.875rem', marginTop: '0.25rem' }}>
                      {lead.location_city}, TX
                      {lead.responsibility_begin_date && (
                        <> · Permit: {new Date(lead.responsibility_begin_date).toLocaleDateString()}</>
                      )}
                      {lead.days_since_permit !== null && lead.days_since_permit !== undefined && (
                        <> ({lead.days_since_permit} days ago)</>
                      )}
                    </div>
                    {lead.existing_location_count > 0 && (
                      <div style={{
                        marginTop: '0.5rem',
                        fontSize: '0.875rem',
                        color: '#0070f3'
                      }}>
                        📍 {lead.existing_location_count} existing location{lead.existing_location_count !== 1 ? 's' : ''}
                      </div>
                    )}
                  </div>
                </div>

                <div style={{
                  display: 'flex',
                  gap: '0.5rem',
                  flexWrap: 'wrap'
                }}>
                  <a
                    href={lead.google_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      padding: '0.5rem 1rem',
                      backgroundColor: '#f5f5f5',
                      color: '#333',
                      textDecoration: 'none',
                      borderRadius: '4px',
                      fontSize: '0.875rem',
                      display: 'inline-block'
                    }}
                  >
                    🔍 Google
                  </a>
                  <a
                    href={lead.linkedin_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      padding: '0.5rem 1rem',
                      backgroundColor: '#f5f5f5',
                      color: '#333',
                      textDecoration: 'none',
                      borderRadius: '4px',
                      fontSize: '0.875rem',
                      display: 'inline-block'
                    }}
                  >
                    💼 LinkedIn
                  </a>
                  <button
                    onClick={() => handleLogCall(lead)}
                    style={{
                      padding: '0.5rem 1rem',
                      backgroundColor: '#0070f3',
                      color: 'white',
                      border: 'none',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      fontSize: '0.875rem'
                    }}
                  >
                    📞 Log Call
                  </button>
                  <button
                    onClick={() => {
                      // Skip functionality - just remove from current view
                      setLeads(leads.filter(l => l.taxpayer_number !== lead.taxpayer_number))
                    }}
                    style={{
                      padding: '0.5rem 1rem',
                      backgroundColor: '#f5f5f5',
                      color: '#666',
                      border: 'none',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      fontSize: '0.875rem'
                    }}
                  >
                    ⏭️ Skip
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </main>

      {showModal && selectedLead && (
        <CallLogModal
          lead={selectedLead}
          onClose={() => setShowModal(false)}
          onSaved={handleCallLogged}
          apiUrl={API_URL}
        />
      )}
    </div>
  )
}
