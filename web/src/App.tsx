import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Shell } from './layouts/Shell'
import { ThemeProvider } from './lib/theme'
import { ToastProvider } from './lib/toast'
import { UploadPage } from './pages/UploadPage'
import { MailListPage } from './pages/MailListPage'
import { MailDetailPage } from './pages/MailDetailPage'
import { TrashPage } from './pages/TrashPage'
import { TagsPage } from './pages/TagsPage'
import { SettingsPage } from './pages/SettingsPage'

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Shell />}>
              <Route index element={<Navigate to="/upload" replace />} />
              <Route path="/upload" element={<UploadPage />} />
              <Route path="/mails" element={<MailListPage />} />
              <Route path="/mails/:id" element={<MailDetailPage />} />
              <Route path="/trash" element={<TrashPage />} />
              <Route path="/tags" element={<TagsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<div className="text-gray-400">页面未找到</div>} />
            </Route>
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </ThemeProvider>
  )
}
