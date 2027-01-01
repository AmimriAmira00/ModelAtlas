import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ProtectedRoute } from './components/ProtectedRoute'
import { DashboardPage } from './pages/DashboardPage'
import { ProvidersPage } from './pages/ProvidersPage'
import { ProviderDetailPage } from './pages/ProviderDetailPage'
import { ModelsPage } from './pages/ModelsPage'
import { ModelDetailPage } from './pages/ModelDetailPage'
import { OfferingDetailPage } from './pages/OfferingDetailPage'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { WorkspacePage } from './pages/WorkspacePage'
import { CollectionsPage } from './pages/CollectionsPage'
import { BookmarksPage } from './pages/BookmarksPage'
import { NotesPage } from './pages/NotesPage'
import { SettingsPage } from './pages/SettingsPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { ModerationPage } from './pages/ModerationPage'
import { lazy, Suspense } from 'react'
import {DiscoveryPage} from './pages/DiscoveryPage'
import {ChangesPage} from './pages/ChangesPage'
const WorkflowPage = lazy(() => import('./pages/WorkflowPage'))
const BenchmarkPage = lazy(async()=>({default:(await import('./pages/BenchmarkPage')).BenchmarkPage}))
const ProjectDetailPage = lazy(async()=>({default:(await import('./pages/ProjectDetailPage')).ProjectDetailPage}))
const CommunityPage = lazy(async()=>({default:(await import('./pages/CommunityPage')).CommunityPage}))

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/discover" element={<DiscoveryPage />} />
        <Route path="/alerts" element={<ProtectedRoute><ChangesPage /></ProtectedRoute>} />
        <Route path="/providers" element={<ProvidersPage />} />
        <Route path="/providers/:id" element={<ProviderDetailPage />} />
        <Route path="/models" element={<ModelsPage />} />
        <Route path="/models/:id" element={<ModelDetailPage />} />
        <Route path="/offerings/:id" element={<OfferingDetailPage />} />
        <Route path="/community" element={<CommunityPage />} />
        <Route path="/benchmarks" element={<ProtectedRoute><BenchmarkPage /></ProtectedRoute>} />
        <Route path="/workflows" element={<ProtectedRoute><Suspense fallback="Loading editor…"><WorkflowPage /></Suspense></ProtectedRoute>} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/projects" element={<ProtectedRoute><ProjectsPage /></ProtectedRoute>} />
        <Route path="/projects/:id" element={<ProtectedRoute><ProjectDetailPage /></ProtectedRoute>} />
        <Route path="/workspace" element={<ProtectedRoute><WorkspacePage /></ProtectedRoute>} />
        <Route path="/collections" element={<ProtectedRoute><CollectionsPage /></ProtectedRoute>} />
        <Route path="/bookmarks" element={<ProtectedRoute><BookmarksPage /></ProtectedRoute>} />
        <Route path="/notes" element={<ProtectedRoute><NotesPage /></ProtectedRoute>} />
        <Route path="/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />
        <Route path="/community/moderation" element={<ProtectedRoute><ModerationPage /></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
