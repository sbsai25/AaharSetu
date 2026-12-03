"""The page anyone reaches by scanning a pack's QR code. No login, no buyer data."""
from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from app.db import get_session
from app.deps import api_error
from app.models import Batch, BatchStatus, Maker, Product
from app.schemas import PublicBatch

router = APIRouter(prefix="/public", tags=["public (QR page)"])

MESSAGES = {
    BatchStatus.active: ("This batch is fine to eat before the best-before date.",
                         "ಈ ಬ್ಯಾಚ್ ಉಪಯೋಗಿಸಲು ಸುರಕ್ಷಿತವಾಗಿದೆ."),
    BatchStatus.recalled: ("RECALLED. Do not eat this product. Contact the maker for a refund.",
                           "ಹಿಂಪಡೆಯಲಾಗಿದೆ. ಈ ಉತ್ಪನ್ನವನ್ನು ತಿನ್ನಬೇಡಿ."),
}


@router.get("/batch/{code}", response_model=PublicBatch)
def batch_status(code: str, session: Session = Depends(get_session)):
    batch = session.exec(select(Batch).where(func.upper(Batch.code) == code.strip().upper())).first()
    # A voided batch was logged by mistake, so to the public it doesn't exist.
    if batch is None or batch.status == BatchStatus.void:
        raise api_error(404, "batch_not_found",
                        "No batch with this code. Check the code printed next to the QR.")
    product = session.get(Product, batch.product_id)
    maker = session.get(Maker, product.maker_id)
    msg_en, msg_kn = MESSAGES[BatchStatus(batch.status)]
    return PublicBatch(
        code=batch.code, batch_no=batch.batch_no,
        product_name=product.name, product_name_kn=product.name_kn,
        maker_name=maker.name, district=maker.district, fssai_no=maker.fssai_no,
        made_on=batch.made_on, best_before=batch.best_before,
        status=BatchStatus(batch.status).value, message_en=msg_en, message_kn=msg_kn,
    )
