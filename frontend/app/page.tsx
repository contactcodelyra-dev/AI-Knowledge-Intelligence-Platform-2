import Link from "next/link";
import { ArrowRight, Bot, Database, FileText, FlaskConical, Search, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white text-slate-900">
      <header className="border-b border-border bg-white/95 sticky top-0 z-10 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-white">
              <Bot className="h-4 w-4" />
            </div>
            <span className="font-semibold tracking-tight">KnowledgeAI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link href="/login">
              <Button variant="ghost">Sign In</Button>
            </Link>
            <Link href="/register">
              <Button>Get Started</Button>
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6 text-center">
          <div className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700 mb-6">
            Hybrid Search · LangGraph Agentic RAG · RAGAS Evaluation
          </div>
          <h1 className="mx-auto max-w-3xl text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
            Enterprise-Grade AI Knowledge Intelligence Platform
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-base text-slate-600 sm:text-lg">
            Transform unstructured documents, PDFs, spreadsheets, and web pages into private, citation-grounded
            knowledge bases powered by Supabase pgvector, Cross-Encoder reranking, and Google Gemini.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
            <Link href="/register">
              <Button size="lg">
                Create Free Account <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link href="/login">
              <Button variant="outline" size="lg">
                Sign In to Workspace
              </Button>
            </Link>
          </div>
        </section>

        <section className="border-t border-border bg-slate-50 py-16">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="grid gap-6 md:grid-cols-3">
              {[
                {
                  icon: Search,
                  title: "Hybrid Search + RRF + Reranking",
                  desc: "Combines pgvector semantic similarity and PostgreSQL Full-Text Search via Reciprocal Rank Fusion and BAAI/bge-reranker-base.",
                },
                {
                  icon: Bot,
                  title: "LangGraph Agentic Workflow",
                  desc: "9-node state machine with query rewriting, document relevance grading, bounded retries, grounding checks, and citation validation.",
                },
                {
                  icon: FileText,
                  title: "14+ Document Formats & URLs",
                  desc: "Dedicated parsers for PDF, DOCX, PPTX, XLSX, CSV, Markdown, HTML, XML, JSON, JSONL, RTF, EPUB, and SSRF-safe web URLs.",
                },
                {
                  icon: ShieldCheck,
                  title: "Row-Level Security & Isolation",
                  desc: "Private per-user knowledge bases enforced by Supabase Auth JWT verification and PostgreSQL RLS policies.",
                },
                {
                  icon: FlaskConical,
                  title: "Automated RAGAS Benchmarking",
                  desc: "Measure Faithfulness, Answer Relevancy, Context Precision, and Context Recall across retrieval strategies.",
                },
                {
                  icon: Database,
                  title: "Unified Supabase Architecture",
                  desc: "PostgreSQL relational data, pgvector embeddings, full-text search, auth, and object storage in one clean stack.",
                },
              ].map((feat) => {
                const Icon = feat.icon;
                return (
                  <div key={feat.title} className="rounded-lg border border-border bg-white p-6 shadow-sm">
                    <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-md bg-blue-50 text-primary">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="text-sm font-semibold text-slate-900">{feat.title}</h3>
                    <p className="mt-2 text-sm text-slate-600">{feat.desc}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
