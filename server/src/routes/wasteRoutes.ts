import { Router } from 'express';
import { Role } from '@prisma/client';
import {
  handleCreateWasteRecord,
  handleGetWasteRecords,
  handleGetWasteAnalyticsSummary,
} from '../controllers/wasteController';
import { authenticateToken, authorizeRole } from '../middleware/auth';
import { validateRequest } from '../middleware/validate';
import { wasteRecordSchema } from '../validators';

const router = Router();

router.use(authenticateToken);
router.use(authorizeRole(Role.FOOD_PROVIDER));

// Provider logs plate waste or unserved surplus
router.post('/', validateRequest(wasteRecordSchema), handleCreateWasteRecord);

// Provider queries waste records with date and type filters
router.get('/', handleGetWasteRecords);

// Provider queries waste analytics summary
router.get('/summary', handleGetWasteAnalyticsSummary);

export default router;
