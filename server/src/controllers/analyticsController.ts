import { Request, Response, NextFunction } from 'express';
import { getProviderAnalytics } from '../services/analyticsService';

export async function handleGetProviderAnalytics(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const { startDate, endDate } = req.query;

    const analytics = await getProviderAnalytics(providerProfileId, {
      startDate: startDate as string,
      endDate: endDate as string,
    });

    return res.status(200).json({
      success: true,
      data: analytics,
    });
  } catch (error) {
    next(error);
  }
}
