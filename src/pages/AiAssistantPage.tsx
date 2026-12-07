import { FilePdfOutlined, ReloadOutlined, SendOutlined, UploadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Empty, Flex, Input, Space, Tag, Typography } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { AssistantApiError, MAX_PDF_BYTES, askQuestion, getAssistantStatus, uploadDocument } from '../api/assistant'
import { PageHeader } from '../components/PageHeader'
import type { AssistantAnswer, UploadedDocument } from '../types/assistant'

const MAX_QUESTION = 500
const DEFAULT_OFFLINE_NOTICE = 'This answer was produced by an offline test stand-in, not by an AI model. It only quotes text from your documents.'

type ServiceStatus = 'loading' | 'available' | 'unavailable'

function checkPdf(file: File): string | null {
  if (!/\.pdf$/i.test(file.name) || file.type !== 'application/pdf') return 'Choose a PDF file (.pdf).'
  if (file.size === 0) return 'The selected file is empty.'
  if (file.size > MAX_PDF_BYTES) return 'The PDF is larger than the 10 MB limit.'
  return null
}

function messageFor(error: unknown): string {
  if (error instanceof AssistantApiError) {
    if (error.status === 503) return 'The AI service is unavailable right now. Please try again later.'
    return error.message
  }
  return 'Something went wrong. Please try again.'
}

export function AiAssistantPage() {
  const fileInput = useRef<HTMLInputElement>(null)
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus>('loading')
  const [documents, setDocuments] = useState<UploadedDocument[]>([])
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [askError, setAskError] = useState<string | null>(null)
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null)

  const refreshStatus = useCallback(async () => {
    setServiceStatus('loading')
    try {
      setServiceStatus((await getAssistantStatus()).available ? 'available' : 'unavailable')
    } catch {
      setServiceStatus('unavailable')
    }
  }, [])

  useEffect(() => {
    let active = true
    getAssistantStatus()
      .then((status) => { if (active) setServiceStatus(status.available ? 'available' : 'unavailable') })
      .catch(() => { if (active) setServiceStatus('unavailable') })
    return () => { active = false }
  }, [])

  async function handleFile(file: File | undefined) {
    if (!file) return
    const problem = checkPdf(file)
    if (problem) { setUploadError(problem); return }
    setUploadError(null)
    setUploading(true)
    try {
      const document = await uploadDocument(file)
      setDocuments((current) => [document, ...current.filter((item) => item.documentId !== document.documentId)])
    } catch (error) {
      setUploadError(messageFor(error))
      if (error instanceof AssistantApiError && (error.status === 503 || error.status === 0)) void refreshStatus()
    } finally {
      setUploading(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  async function handleAsk() {
    const text = question.trim()
    if (!text || asking) return
    setAsking(true)
    setAskError(null)
    setAnswer(null)
    try {
      setAnswer(await askQuestion(text))
    } catch (error) {
      setAskError(messageFor(error))
      if (error instanceof AssistantApiError && (error.status === 503 || error.status === 0)) void refreshStatus()
    } finally {
      setAsking(false)
    }
  }

  // The offline notice belongs to generated output. A "not enough information" reply is not an answer.
  const showOfflineWarning = answer !== null && !answer.generation.isGenerativeAi && answer.status !== 'insufficient_context'
  const statusTag = serviceStatus === 'loading' ? <Tag color="default">Checking…</Tag>
    : serviceStatus === 'available' ? <Tag color="green">Available</Tag> : <Tag color="red">Unavailable</Tag>

  return (
    <>
      <PageHeader title="AI Assistant" description="Upload a PDF, then ask questions answered only from your uploaded documents, with sources." />
      <Alert className="section-card" type="info" showIcon style={{ marginBottom: 18 }} title="Single demo workspace" description="This demo has no sign-in and no user separation. Every document uploaded here is shared with everyone who uses this app, and questions search all of them. Do not upload confidential files." />

      <Card className="section-card" style={{ marginBottom: 18 }}>
        <Flex justify="space-between" align="center" wrap gap={8}>
          <Space role="status" aria-live="polite"><strong>AI service</strong>{statusTag}</Space>
          <Button icon={<ReloadOutlined />} loading={serviceStatus === 'loading'} onClick={() => void refreshStatus()}>Refresh status</Button>
        </Flex>
        {serviceStatus === 'unavailable' && <Alert style={{ marginTop: 12 }} type="warning" showIcon title="The AI service cannot be reached" description="Uploads and questions will fail until it is running again. Use Refresh status to check again." />}
      </Card>

      <Card className="section-card" title="1. Upload a PDF" style={{ marginBottom: 18 }}>
        <input ref={fileInput} type="file" accept="application/pdf,.pdf" hidden aria-label="PDF file" onChange={(event) => void handleFile(event.target.files?.[0])} />
        <Space orientation="vertical" style={{ width: '100%' }}>
          <Button type="primary" icon={<UploadOutlined />} loading={uploading} onClick={() => fileInput.current?.click()}>{uploading ? 'Uploading and indexing…' : 'Choose PDF'}</Button>
          <Typography.Text type="secondary">PDF only, up to 10 MB. Text-based PDFs only: scanned images are not read.</Typography.Text>
          {uploadError && <Alert type="error" showIcon title={uploadError} closable={{ onClose: () => setUploadError(null) }} />}
          {documents.length > 0 && (
            <div>
              <strong>Ready to search (this session)</strong>
              <ul style={{ listStyle: 'none', margin: '8px 0 0', padding: 0 }}>
                {documents.map((document) => (
                  <li key={document.documentId} style={{ padding: '6px 0', borderTop: '1px solid #f0f0f0' }}>
                    <Space><FilePdfOutlined aria-hidden="true" /><span>{document.filename}</span><Tag color="green">Indexed</Tag><Typography.Text type="secondary">{document.pageCount} pages · {document.chunkCount} sections</Typography.Text></Space>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Space>
      </Card>

      <Card className="section-card" title="2. Ask a question" style={{ marginBottom: 18 }}>
        <Space.Compact style={{ width: '100%' }}>
          <Input value={question} maxLength={MAX_QUESTION} placeholder="For example: How many days do customers have to request a refund?" aria-label="Question" disabled={asking} onChange={(event) => setQuestion(event.target.value)} onPressEnter={() => void handleAsk()} />
          <Button type="primary" icon={<SendOutlined />} loading={asking} disabled={!question.trim()} onClick={() => void handleAsk()}>Ask</Button>
        </Space.Compact>
        {askError && <Alert style={{ marginTop: 14 }} type="error" showIcon title={askError} />}
      </Card>

      <Card className="section-card" title="Answer" loading={asking}>
        {!answer && !askError && <Empty description="Upload a PDF and ask a question. Answers and sources appear here." />}
        {answer && (
          <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
            {showOfflineWarning && <Alert type="warning" showIcon title="Offline demo output, not AI-generated" description={answer.generation.notice ?? DEFAULT_OFFLINE_NOTICE} />}
            {answer.status === 'answered' && answer.answer && <Typography.Paragraph style={{ marginBottom: 0 }}>{answer.answer}</Typography.Paragraph>}
            {answer.status === 'insufficient_context' && <Alert type="info" showIcon title="Not enough information" description={answer.message ?? 'The uploaded documents do not contain enough relevant information to answer this question.'} />}
            {answer.status === 'rejected' && <Alert type="warning" showIcon title="Answer withheld" description={answer.message ?? 'A draft answer could not be verified against the documents, so it was not shown.'} />}
            {answer.citations.length > 0 && (
              <div>
                <strong>Sources</strong>
                <ul style={{ listStyle: 'none', margin: '8px 0 0', padding: 0 }}>
                  {answer.citations.map((citation) => (
                    <li key={`${citation.marker}-${citation.documentId}-${citation.chunkIndex}`} style={{ border: '1px solid #f0f0f0', borderRadius: 8, padding: '10px 14px', marginBottom: 8 }}>
                      <Space wrap><Tag>{citation.marker}</Tag><strong>{citation.documentName}</strong><span>Page {citation.pageNumber}</span></Space>
                      <div><Typography.Text type="secondary">“{citation.excerpt}”</Typography.Text></div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {answer.status !== 'insufficient_context' && <Typography.Text type="secondary">Generated by: {answer.generation.provider} ({answer.generation.model}){answer.generation.isGenerativeAi ? '' : ' · not a generative AI model'}</Typography.Text>}
          </Space>
        )}
      </Card>
    </>
  )
}
