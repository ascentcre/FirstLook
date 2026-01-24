'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'

interface StatsData {
  period: string
  activity: {
    total_calls: number
    conversations: number
    meetings: number
  }
  by_lead_status: Array<{
    status: string
    total: number
    converted: number
    rate: number
  }>
  by_naics: Array<{
    naics_prefix: string
    total: number
    converted: number
    rate: number
  }>
  by_timing: Array<{
    bucket: string
    total: number
    converted: number
    rate: number
  }>
}

export default function StatsPage() {
  const [stats, setStats] = useState<StatsData | null>(null)
  const [loading, setLoading] = useState(true)

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

  useEffect(() => {
    fetchStats()
  }, [])

  const fetchStats = async () => {
    try {
      const response = await fetch(`${API_URL}/api/stats`)
      const data = await response.json()
      setStats(data)
    } catch (error) {
      console.error('Error fetching stats:', error)
    } finally {
      setLoading(false)
    }
  }

  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      golden_window: '🟢 Golden Window',
      expansion: '🚀 Expansion',
      rocket_ship: '📈 Rocket Ship',
      distressed: '⚠️ Distressed',
      new_entrant: '🔵 New Entrant',
      standard: '⚪ Standard'
    }
    return labels[status] || status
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
        <Link
          href="/"
          style={{
            padding: '0.5rem 1rem',
            backgroundColor: '#0070f3',
            color: 'white',
            textDecoration: 'none',
            borderRadius: '4px'
          }}
        >
          Back to Calls
        </Link>
      </header>

      <main style={{ padding: '2rem', maxWidth: '1200px', margin: '0 auto' }}>
        <h2 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 600 }}>
          MY STATS
          {stats && <span style={{ marginLeft: '1rem', fontSize: '1rem', fontWeight: 400, color: '#666' }}>
            Last 30 days
          </span>}
        </h2>

        {loading ? (
          <div style={{ textAlign: 'center', padding: '3rem' }}>
            Loading stats...
          </div>
        ) : !stats ? (
          <div style={{ textAlign: 'center', padding: '3rem', color: '#666' }}>
            No stats available. Make some calls to see your metrics.
          </div>
        ) : (
          <>
            {/* Activity Section */}
            <div style={{
              backgroundColor: 'white',
              borderRadius: '8px',
              padding: '1.5rem',
              marginBottom: '2rem',
              border: '1px solid #e0e0e0'
            }}>
              <h3 style={{ marginTop: 0, marginBottom: '1rem', fontSize: '1.125rem', fontWeight: 600 }}>
                ACTIVITY
              </h3>
              <div style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(3, 1fr)',
                gap: '2rem'
              }}>
                <div>
                  <div style={{ fontSize: '2rem', fontWeight: 600, color: '#0070f3' }}>
                    {stats.activity.total_calls}
                  </div>
                  <div style={{ color: '#666', fontSize: '0.875rem' }}>Total Calls</div>
                </div>
                <div>
                  <div style={{ fontSize: '2rem', fontWeight: 600, color: '#0070f3' }}>
                    {stats.activity.conversations}
                  </div>
                  <div style={{ color: '#666', fontSize: '0.875rem' }}>Conversations</div>
                </div>
                <div>
                  <div style={{ fontSize: '2rem', fontWeight: 600, color: '#0070f3' }}>
                    {stats.activity.meetings}
                  </div>
                  <div style={{ color: '#666', fontSize: '0.875rem' }}>Meetings</div>
                </div>
              </div>
            </div>

            {/* What's Working Section */}
            <div style={{
              backgroundColor: 'white',
              borderRadius: '8px',
              padding: '1.5rem',
              marginBottom: '2rem',
              border: '1px solid #e0e0e0'
            }}>
              <h3 style={{ marginTop: 0, marginBottom: '1.5rem', fontSize: '1.125rem', fontWeight: 600 }}>
                WHAT'S WORKING
              </h3>

              {/* Best Lead Types */}
              <div style={{ marginBottom: '2rem' }}>
                <h4 style={{ marginBottom: '1rem', fontSize: '1rem', fontWeight: 600 }}>
                  Best Lead Types:
                </h4>
                {stats.by_lead_status.length === 0 ? (
                  <div style={{ color: '#666', fontSize: '0.875rem' }}>No data yet</div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                    {stats.by_lead_status.map((item, idx) => (
                      <div key={item.status} style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '0.75rem',
                        backgroundColor: '#f5f5f5',
                        borderRadius: '4px'
                      }}>
                        <div>
                          <span style={{ fontWeight: 600 }}>
                            {idx + 1}. {getStatusLabel(item.status)}
                          </span>
                          <span style={{ color: '#666', marginLeft: '0.5rem' }}>
                            → {Math.round(item.rate * 100)}% conversion ({item.converted}/{item.total})
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Best NAICS */}
              <div style={{ marginBottom: '2rem' }}>
                <h4 style={{ marginBottom: '1rem', fontSize: '1rem', fontWeight: 600 }}>
                  Best NAICS:
                </h4>
                {stats.by_naics.length === 0 ? (
                  <div style={{ color: '#666', fontSize: '0.875rem' }}>No data yet</div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                    {stats.by_naics.map((item, idx) => (
                      <div key={item.naics_prefix} style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '0.75rem',
                        backgroundColor: '#f5f5f5',
                        borderRadius: '4px'
                      }}>
                        <div>
                          <span style={{ fontWeight: 600 }}>
                            {idx + 1}. {item.naics_prefix}
                          </span>
                          <span style={{ color: '#666', marginLeft: '0.5rem' }}>
                            → {Math.round(item.rate * 100)}% conversion ({item.converted}/{item.total})
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Best Timing */}
              <div>
                <h4 style={{ marginBottom: '1rem', fontSize: '1rem', fontWeight: 600 }}>
                  Best Timing:
                </h4>
                {stats.by_timing.length === 0 ? (
                  <div style={{ color: '#666', fontSize: '0.875rem' }}>No data yet</div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                    {stats.by_timing
                      .sort((a, b) => b.rate - a.rate)
                      .map((item, idx) => (
                        <div key={item.bucket} style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          padding: '0.75rem',
                          backgroundColor: '#f5f5f5',
                          borderRadius: '4px'
                        }}>
                          <div>
                            <span style={{ fontWeight: 600 }}>
                              {idx + 1}. {item.bucket}
                            </span>
                            <span style={{ color: '#666', marginLeft: '0.5rem' }}>
                              → {Math.round(item.rate * 100)}% conversion ({item.converted}/{item.total})
                            </span>
                          </div>
                        </div>
                      ))}
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
