export interface UploadedDocument { documentId: string; filename: string; pageCount: number; chunkCount: number; status: 'indexed' }

export interface AssistantCitation {
  marker: string
  documentName: string
  documentId: string
  pageNumber: number
  chunkIndex: number
  excerpt: string
}

export interface AssistantAnswer {
  status: 'answered' | 'insufficient_context' | 'rejected'
  answer: string | null
  message: string | null
  reason: string | null
  citations: AssistantCitation[]
  retrieval: { retrieved: number; relevant: number }
  generation: { provider: string; model: string; isGenerativeAi: boolean; llmCalled: boolean; notice: string | null }
}
