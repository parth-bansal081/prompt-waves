import Link from 'next/link';

export function Footer() {
  return (
    <footer className="bg-white border-t border-gray-200 mt-auto">
      <div className="container mx-auto px-4 py-6">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div>
            <h3 className="font-semibold text-gray-900 mb-2">PromptWaves</h3>
            <p className="text-sm text-gray-600">
              Autonomous AI Research Desk for Indian Stocks.
              Paper trading only. Education, not advice.
            </p>
          </div>
          
          <div>
            <h3 className="font-semibold text-gray-900 mb-2">Quick Links</h3>
            <ul className="space-y-1 text-sm">
              <li><Link href="/disclosures" className="text-gray-600 hover:text-primary-600">Disclosures</Link></li>
              <li><Link href="/metrics" className="text-gray-600 hover:text-primary-600">Metrics</Link></li>
              <li><Link href="/portfolio" className="text-gray-600 hover:text-primary-600">Portfolio</Link></li>
              <li><Link href="/blocked" className="text-gray-600 hover:text-primary-600">Blocked Items</Link></li>
            </ul>
          </div>
          
          <div>
            <h3 className="font-semibold text-gray-900 mb-2">Key Reminders</h3>
            <ul className="space-y-1 text-sm text-gray-600">
              <li>• No real money traded</li>
              <li>• No guaranteed returns</li>
              <li>• Data from aggregators may lag</li>
              <li>• 20-day signal is weak</li>
            </ul>
          </div>
        </div>
        
        <div className="mt-6 pt-6 border-t border-gray-200 text-center text-xs text-gray-500">
          <p>PromptWaves - Hackathon Project | Built with Next.js, FastAPI, Gemini</p>
        </div>
      </div>
    </footer>
  );
}