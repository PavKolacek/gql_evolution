import uuid
import strawberry

from uoishelpers.dataloaders.IDLoader import IDLoader
from src.ServiceDefinitions.BaseService import ServiceExceptionWithCode
from src.DBDefinitions import AnnotationModel
from src.ServiceDefinitions.BaseService import BaseService
from src.ServiceDefinitions.ServiceContext import ServiceContext


class AnnotationService(BaseService[IDLoader[AnnotationModel]]):
    @classmethod
    async def getLoader(cls, ctx: ServiceContext) -> IDLoader[AnnotationModel]:
        return ctx.loaders.AnnotationModel
    
    @classmethod
    async def UpdateAnnotation(cls, ctx, entity):
        user = ctx.user
        user_id = (
            user.get("id")
            if isinstance(user, dict)
            else getattr(user, "id", None)
        )

        try:
            user_id = uuid.UUID(str(user_id))
        except (ValueError, TypeError):
            raise ServiceExceptionWithCode(
                "Invalid user ID",
                code="7d5f1a82-391c-4c80-a412-3b77b421eb59",
                location="UpdateAnnotation",
            )

        row = await cls.ReadById(ctx, entity.id)

        if row is None:
            raise ServiceExceptionWithCode(
                "Annotation not found",
                code="93c5bdf2-52a1-4f90-bd7a-5100e26a17c8",
                location="UpdateAnnotation",
            )

        if row.owner_id != user_id:
            raise ServiceExceptionWithCode(
                "You are not authorized to update this annotation",
                code="b3a5f7c2-80d1-4e92-9b63-251dca780e41",
                location="UpdateAnnotation",
            )
        for field in ("title", "content"):
            if getattr(entity, field, strawberry.UNSET) is None:
                raise ServiceExceptionWithCode(
                    f"{field} cannot be null",
                    code="fc6c125b-73c5-4e31-9cd4-ea39729f3f51",
                    location="UpdateAnnotation",
                )

        type_id = getattr(
            entity, "annotation_type_id", strawberry.UNSET
        )

        if type_id is not strawberry.UNSET and type_id is not None:
            annotation_type = await ctx.loaders.AnnotationTypeModel.load(
                type_id
            )

            if annotation_type is None:
                raise ServiceExceptionWithCode(
                    "Annotation type not found",
                    code="9dc83e54-37a2-4c18-a80e-3c7b94f01526",
                    location="UpdateAnnotation",
                )
            
        entity.changedby_id = user_id

        result = await cls.Update(ctx, entity)

        if result is None:
            raise ServiceExceptionWithCode(
                "Annotation update conflict",
                code="8d2062a1-8c4f-4ec1-a813-2d55e304c976",
                location="UpdateAnnotation",
            )

        return result