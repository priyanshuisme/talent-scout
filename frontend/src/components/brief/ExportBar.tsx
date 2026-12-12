import { useState } from 'react'
import { Check, Copy, FileJson, FileText } from 'lucide-react'
import { Button } from '../ui/Button'
import { copyText, downloadText } from '../../lib/download'
import { slug } from '../../lib/format'
import type { MarketBrief } from '../../lib/types'

export function ExportBar({ brief, markdown }: { brief: MarketBrief; markdown: string | null }) {
  const [copied, setCopied] = useState<'ok' | 'fail' | null>(null)
  const base = `brief-${slug(brief.role)}-${slug(brief.location)}`
  return (
    <div className="flex flex-wrap gap-2">
      <Button size="sm" variant="secondary" aria-label="Download JSON" title="Download the brief as JSON" icon={<FileJson className="size-4" />}
        onClick={() => downloadText(`${base}.json`, JSON.stringify(brief, null, 2), 'application/json')}>
        JSON
      </Button>
      <Button size="sm" variant="secondary" aria-label="Download Markdown" title="Download the brief as Markdown" icon={<FileText className="size-4" />} disabled={!markdown}
        onClick={() => markdown && downloadText(`${base}.md`, markdown, 'text/markdown')}>
        Markdown
      </Button>
      <Button size="sm" variant="secondary" disabled={!markdown}
        icon={copied === 'ok' ? <Check className="size-4 text-emerald-500" /> : <Copy className="size-4" />}
        onClick={async () => {
          if (!markdown) return
          setCopied((await copyText(markdown)) ? 'ok' : 'fail')
          setTimeout(() => setCopied(null), 1800)
        }}>
        {copied === 'ok' ? 'Copied' : copied === 'fail' ? 'Copy failed' : 'Copy Markdown'}
      </Button>
    </div>
  )
}
