import { Router } from 'express';
import { handleGetUserNotifications, handleMarkAsRead, handleMarkAllAsRead } from '../controllers/notificationController';
import { authenticateToken } from '../middleware/auth';

const router = Router();
router.use(authenticateToken);
router.get('/', handleGetUserNotifications);
router.patch('/read-all', handleMarkAllAsRead);
router.patch('/:id/read', handleMarkAsRead);
export default router;
