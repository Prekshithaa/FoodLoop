import { MealType } from '@prisma/client';
import { prisma } from '../config/db';

export async function createMealHistory(
  providerProfileId: string,
  data: {
    mealDate: string;
    mealType: MealType;
    menu: string;
    expectedAttendance: number;
    actualAttendance: number;
    preparedKg: number;
    plateWasteKg?: number;
    surplusKg?: number;
    notes?: string | null;
  }
) {
  const plateWaste = Number(data.plateWasteKg || 0);
  const surplus = Number(data.surplusKg || 0);
  const prepared = Number(data.preparedKg);
  const consumed = Math.max(0, prepared - plateWaste - surplus);

  const mealDate = new Date(data.mealDate);

  // Store in MealHistory
  const record = await prisma.mealHistory.create({
    data: {
      providerId: providerProfileId,
      mealDate,
      mealType: data.mealType,
      menu: data.menu.trim(),
      expectedAttendance: data.expectedAttendance,
      actualAttendance: data.actualAttendance,
      preparedKg: prepared,
      plateWasteKg: plateWaste,
      surplusKg: surplus,
      consumedKg: Number(consumed.toFixed(2)),
      notes: data.notes ? data.notes.trim() : null,
    },
  });

  // Also create corresponding DailyMeal record for consistency
  await prisma.dailyMeal.create({
    data: {
      providerId: providerProfileId,
      mealDate,
      mealType: data.mealType,
      menu: data.menu.trim(),
      expectedAttendance: data.expectedAttendance,
      actualAttendance: data.actualAttendance,
      preparedKg: prepared,
      plateWasteKg: plateWaste,
      surplusKg: surplus,
      consumedKg: Number(consumed.toFixed(2)),
      notes: data.notes ? data.notes.trim() : null,
    },
  });

  // Also record waste if plate waste or unserved surplus was logged
  if (plateWaste > 0) {
    await prisma.wasteRecord.create({
      data: {
        providerId: providerProfileId,
        wasteType: 'PLATE_WASTE',
        mealType: data.mealType,
        dishName: data.menu.trim(),
        quantityKg: plateWaste,
        recordDate: mealDate,
        notes: `Recorded via Daily Meal Preparation: ${data.notes || ''}`,
      },
    });
  }

  if (surplus > 0) {
    await prisma.wasteRecord.create({
      data: {
        providerId: providerProfileId,
        wasteType: 'UNSERVED_SURPLUS',
        mealType: data.mealType,
        dishName: data.menu.trim(),
        quantityKg: surplus,
        recordDate: mealDate,
        notes: `Recorded via Daily Meal Preparation: ${data.notes || ''}`,
      },
    });
  }

  return {
    ...record,
    mealDate: record.mealDate.toISOString().split('T')[0],
    preparedKg: Number(record.preparedKg),
    plateWasteKg: Number(record.plateWasteKg),
    surplusKg: Number(record.surplusKg),
    consumedKg: Number(record.consumedKg),
  };
}

export async function getMealHistory(
  providerProfileId: string,
  filters?: {
    mealType?: MealType;
    menuSearch?: string;
    startDate?: string;
    endDate?: string;
  }
) {
  const where: any = { providerId: providerProfileId };

  if (filters?.mealType) {
    where.mealType = filters.mealType;
  }

  if (filters?.menuSearch) {
    where.menu = { contains: filters.menuSearch, mode: 'insensitive' };
  }

  if (filters?.startDate || filters?.endDate) {
    where.mealDate = {};
    if (filters.startDate) where.mealDate.gte = new Date(filters.startDate);
    if (filters.endDate) where.mealDate.lte = new Date(filters.endDate);
  }

  const records = await prisma.mealHistory.findMany({
    where,
    orderBy: [{ mealDate: 'desc' }, { createdAt: 'desc' }],
  });

  return records.map((r) => ({
    ...r,
    mealDate: r.mealDate.toISOString().split('T')[0],
    preparedKg: Number(r.preparedKg),
    plateWasteKg: Number(r.plateWasteKg),
    surplusKg: Number(r.surplusKg),
    consumedKg: Number(r.consumedKg),
  }));
}
