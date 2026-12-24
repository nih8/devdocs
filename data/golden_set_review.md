# Golden Set Review Sheet — NEEDS HUMAN REVIEW

> **Status:** NEEDS HUMAN REVIEW. Every question and expected_chunk_ids entry below was drafted from real indexed Chroma chunks. Please confirm each chunk truly contains the answer (and edit data/golden_set.json if any ID or reference answer should change).

Counts: 30 single, 5 multi, 5 exact_term, 5 ersion_sensitive, 5 unanswerable (10 held_out: true).

## q001 (single, v0.168.4)
**Q:** How do I restrict a path parameter to a fixed set of string values?
**Draft ref:** Define a subclass of StrEnum with the allowed values and use it as the type annotation for the path parameter.
- 0.168.4:tutorial/path-params.md#path-parameters-path-parameters-predefined-values-predefined-values:0 — Path Parameters { #path-parameters } > Predefined values { #predefined-values }  If you have a *path operation* that receives a *path parameter*, but you want the possible valid *path parameter* values to be predefined, you can use a standard Python <abbr titl...
- 0.168.4:tutorial/path-params.md#path-parameters-path-parameters-predefined-values-predefined-values-create-an-enum-class-create-an-enum-class:0 — Path Parameters { #path-parameters } > Predefined values { #predefined-values } > Create an `Enum` class { #create-an-enum-class }  Import `StrEnum` and create a subclass that inherits from it.  `StrEnum` members are also strings, so the API docs will know tha...

## q002 (single, v0.168.4)
**Q:** How do I make a query parameter optional in a FastAPI endpoint?
**Draft ref:** Give the parameter a default value of None (for example `q: str | None = None`).
- 0.168.4:tutorial/query-params.md#query-parameters-query-parameters-optional-parameters-optional-parameters:0 — Query Parameters { #query-parameters } > Optional parameters { #optional-parameters }  The same way, you can declare optional query parameters, by setting their default to `None`:  ```python from fastapi import FastAPI  app = FastAPI()  @app.get("/items/{item_...

## q003 (single, v0.168.4)
**Q:** What happens when I declare a query parameter with type `bool`?
**Draft ref:** FastAPI automatically converts truthy/falsy string values like `1`, `true`, `on`, `yes` to Python `bool`.
- 0.168.4:tutorial/query-params.md#query-parameters-query-parameters-query-parameter-type-conversion-query-parameter-type-conversion:0 — Query Parameters { #query-parameters } > Query parameter type conversion { #query-parameter-type-conversion }  You can also declare `bool` types, and they will be converted:  ```python from fastapi import FastAPI  app = FastAPI()  @app.get("/items/{item_id}") ...

## q004 (single, v0.168.4)
**Q:** How can an endpoint accept the same query parameter multiple times as a list?
**Draft ref:** Declare it explicitly with `Query()` and type `list[str] | None = None` (or `Annotated[list[str] | None, Query()] = None`).
- 0.168.4:tutorial/query-params-str-validations.md#query-parameters-and-string-validations-query-parameters-and-string-validations-query-parameter-list-multiple-values-query-parameter-list-multiple-values:0 — Query Parameters and String Validations { #query-parameters-and-string-validations } > Query parameter list / multiple values { #query-parameter-list-multiple-values }  When you define a query parameter explicitly with `Query` you can also declare it to receiv...

## q005 (single, v0.168.4)
**Q:** How do I validate that a numeric path parameter is greater than or equal to 1?
**Draft ref:** Use `Path(ge=1)` with `Annotated` (for example `Annotated[int, Path(ge=1)]`).
- 0.168.4:tutorial/path-params-numeric-validations.md#path-parameters-and-numeric-validations-path-parameters-and-numeric-validations-number-validations-greater-than-or-equal-number-validations-greater-than-or-equal:0 — Path Parameters and Numeric Validations { #path-parameters-and-numeric-validations } > Number validations: greater than or equal { #number-validations-greater-than-or-equal }  With `Query` and `Path` (and others you'll see later) you can declare number constra...

## q006 (single, v0.168.4)
**Q:** How do I define a JSON request body schema in FastAPI?
**Draft ref:** Import `BaseModel` from `pydantic`, create a subclass with typed attributes, and use it as a parameter type.
- 0.168.4:tutorial/body.md#request-body-request-body-import-pydantic-s-basemodel-import-pydantics-basemodel:0 — Request Body { #request-body } > Import Pydantic's `BaseModel` { #import-pydantics-basemodel }  First, you need to import `BaseModel` from `pydantic`:  ```python from fastapi import FastAPI from pydantic import BaseModel  class Item(BaseModel):     name: str  ...
- 0.168.4:tutorial/body.md#request-body-request-body-create-your-data-model-create-your-data-model:0 — Request Body { #request-body } > Create your data model { #create-your-data-model }  Then you declare your data model as a class that inherits from `BaseModel`.  Use standard Python types for all the attributes:  ```python from fastapi import FastAPI from pyda...

## q007 (single, v0.168.4)
**Q:** How do I wrap a single Pydantic body parameter inside a top-level JSON key named after the parameter?
**Draft ref:** Pass `embed=True` to `Body(embed=True)`.
- 0.168.4:tutorial/body-multiple-params.md#body-multiple-parameters-body-multiple-parameters-embed-a-single-body-parameter-embed-a-single-body-parameter:0 — Body - Multiple Parameters { #body-multiple-parameters } > Embed a single body parameter { #embed-a-single-body-parameter }  Let's say you only have a single `item` body parameter from a Pydantic model `Item`.  By default, **FastAPI** will then expect its body...

## q008 (single, v0.168.4)
**Q:** How do I add validation constraints directly to attributes inside a Pydantic request model?
**Draft ref:** Import `Field` from `pydantic` and assign `Field(...)` constraints to the model attributes.
- 0.168.4:tutorial/body-fields.md#body-fields-body-fields-import-field-import-field:0 — Body - Fields { #body-fields } > Import `Field` { #import-field }  First, you have to import it:  ```python from typing import Annotated  from fastapi import Body, FastAPI from pydantic import BaseModel, Field  app = FastAPI()  class Item(BaseModel):     name:...
- 0.168.4:tutorial/body-fields.md#body-fields-body-fields-declare-model-attributes-declare-model-attributes:0 — Body - Fields { #body-fields } > Declare model attributes { #declare-model-attributes }  You can then use `Field` with model attributes:  ```python from typing import Annotated  from fastapi import Body, FastAPI from pydantic import BaseModel, Field  app = Fas...

## q009 (single, v0.168.4)
**Q:** Can a Pydantic model attribute be a list of another Pydantic model?
**Draft ref:** Yes, you can declare a field with a subtype such as `list[Image] | None = None`.
- 0.168.4:tutorial/body-nested-models.md#body-nested-models-body-nested-models-attributes-with-lists-of-submodels-attributes-with-lists-of-submodels:0 — Body - Nested Models { #body-nested-models } > Attributes with lists of submodels { #attributes-with-lists-of-submodels }  You can also use Pydantic models as subtypes of `list`, `set`, etc.:  ```python from fastapi import FastAPI from pydantic import BaseMode...

## q010 (single, v0.168.4)
**Q:** How do I read a browser cookie value in an endpoint?
**Draft ref:** Import `Cookie` from `fastapi` and declare the parameter with `Annotated[str | None, Cookie()] = None`.
- 0.168.4:tutorial/cookie-params.md#cookie-parameters-cookie-parameters-import-cookie-import-cookie:0 — Cookie Parameters { #cookie-parameters } > Import `Cookie` { #import-cookie }  First import `Cookie`:  ```python from typing import Annotated  from fastapi import Cookie, FastAPI  app = FastAPI()  @app.get("/items/") async def read_items(ads_id: Annotated[str ...

## q011 (single, v0.168.4)
**Q:** Why does FastAPI convert underscores to hyphens in header parameter names?
**Draft ref:** Most standard HTTP headers use hyphens, and underscores are invalid in Python identifiers, so `Header` converts underscores automatically unless disabled.
- 0.168.4:tutorial/header-params.md#header-parameters-header-parameters-automatic-conversion-automatic-conversion:0 — Header Parameters { #header-parameters } > Automatic conversion { #automatic-conversion }  `Header` has a little extra functionality on top of what `Path`, `Query` and `Cookie` provide.  Most of the standard headers are separated by a "hyphen" character, also ...

## q012 (single, v0.168.4)
**Q:** How do I return only the fields that were actually set instead of all default values in a response model?
**Draft ref:** Set `response_model_exclude_unset=True` on the path operation decorator.
- 0.168.4:tutorial/response-model.md#response-model-return-type-response-model-return-type-response-model-encoding-parameters-response-model-encoding-parameters-use-the-response-model-exclude-unset-parameter-use-the-response-model-exclude-unset-parameter:0 — Response Model - Return Type { #response-model-return-type } > Response Model encoding parameters { #response-model-encoding-parameters } > Use the `response_model_exclude_unset` parameter { #use-the-response-model-exclude-unset-parameter }  You can set the *p...

## q013 (single, v0.168.4)
**Q:** How do I declare that an endpoint can return one of two different Pydantic models?
**Draft ref:** Use a `Union` (or `ModelA | ModelB` in Python 3.10+) as `response_model` or return type annotation.
- 0.168.4:tutorial/extra-models.md#extra-models-extra-models-union-or-anyof-union-or-anyof:0 — Extra Models { #extra-models } > `Union` or `anyOf` { #union-or-anyof }  You can declare a response to be the `Union` of two or more types, that means, that the response would be any of them.  It will be defined in OpenAPI with `anyOf`.  To do that, use the st...
- 0.168.4:tutorial/extra-models.md#extra-models-extra-models-union-or-anyof-union-or-anyof-union-in-python-3-10-union-in-python-3-10:0 — Extra Models { #extra-models } > `Union` or `anyOf` { #union-or-anyof } > `Union` in Python 3.10 { #union-in-python-3-10 }  In this example we pass `Union[PlaneItem, CarItem]` as the value of the argument `response_model`.  Because we are passing it as a **val...

## q014 (single, v0.168.4)
**Q:** How do I make a POST endpoint return HTTP 201 Created?
**Draft ref:** Pass `status_code=201` (or `status.HTTP_201_CREATED`) to the path operation decorator.
- 0.168.4:tutorial/response-status-code.md#response-status-code-response-status-code:0 — Response Status Code { #response-status-code }  The same way you can specify a response model, you can also declare the HTTP status code used for the response with the parameter `status_code` in any of the *path operations*:  * `@app.get()` * `@app.post()` * `...
- 0.168.4:tutorial/response-status-code.md#response-status-code-response-status-code-shortcut-to-remember-the-names-shortcut-to-remember-the-names:0 — Response Status Code { #response-status-code } > Shortcut to remember the names { #shortcut-to-remember-the-names }  Let's see the previous example again:  ```python from fastapi import FastAPI  app = FastAPI()  @app.post("/items/", status_code=201) async def ...

## q015 (single, v0.168.4)
**Q:** What extra package do I need to install before using `Form` parameters?
**Draft ref:** Install `python-multipart`.
- 0.168.4:tutorial/request-forms.md#form-data-form-data:0 — Form Data { #form-data }  When you need to receive form fields instead of JSON, you can use `Form`.  /// note  To use forms, first install [`python-multipart`](https://github.com/Kludex/python-multipart).  Add it to your project:  ```console $ uv add python-mu...

## q016 (single, v0.168.4)
**Q:** How do I handle uploaded files in a FastAPI route using `UploadFile`?
**Draft ref:** Import `UploadFile` from `fastapi` and declare a route parameter typed as `UploadFile`.
- 0.168.4:tutorial/request-files.md#request-files-request-files-import-file-import-file:0 — Request Files { #request-files } > Import `File` { #import-file }  Import `File` and `UploadFile` from `fastapi`:  ```python from typing import Annotated  from fastapi import FastAPI, File, UploadFile  app = FastAPI()  @app.post("/files/") async def create_fil...

## q017 (single, v0.168.4)
**Q:** How do I attach custom HTTP response headers when raising an `HTTPException`?
**Draft ref:** Pass the `headers={...}` dictionary argument to `HTTPException`.
- 0.168.4:tutorial/handling-errors.md#handling-errors-handling-errors-add-custom-headers-add-custom-headers:0 — Handling Errors { #handling-errors } > Add custom headers { #add-custom-headers }  There are some situations where it's useful to be able to add custom headers to the HTTP error. For example, for some types of security.  You probably won't need to use it direc...

## q018 (single, v0.168.4)
**Q:** How do I mark an endpoint as deprecated in the OpenAPI schema?
**Draft ref:** Pass `deprecated=True` to the path operation decorator.
- 0.168.4:tutorial/path-operation-configuration.md#path-operation-configuration-path-operation-configuration-deprecate-a-path-operation-deprecate-a-path-operation:0 — Path Operation Configuration { #path-operation-configuration } > Deprecate a *path operation* { #deprecate-a-path-operation }  If you need to mark a *path operation* as <dfn title="obsolete, recommended not to use it">deprecated</dfn>, but without removing it,...

## q019 (single, v0.168.4)
**Q:** How do I convert a Pydantic model containing a `datetime` into JSON-compatible types?
**Draft ref:** Pass the object to `jsonable_encoder()` from `fastapi.encoders`.
- 0.168.4:tutorial/encoder.md#json-compatible-encoder-json-compatible-encoder:0 — JSON Compatible Encoder { #json-compatible-encoder }  There are some cases where you might need to convert a data type (like a Pydantic model) to something compatible with JSON (like a `dict`, `list`, etc).  For example, if you need to store it in a database. ...
- 0.168.4:tutorial/encoder.md#json-compatible-encoder-json-compatible-encoder-using-the-jsonable-encoder-using-the-jsonable-encoder:0 — JSON Compatible Encoder { #json-compatible-encoder } > Using the `jsonable_encoder` { #using-the-jsonable-encoder }  Let's imagine that you have a database `fake_db` that only receives JSON compatible data.  For example, it doesn't receive `datetime` objects, ...

## q020 (single, v0.168.4)
**Q:** How do I create a reusable dependency function and inject it into a route?
**Draft ref:** Write a callable dependency function and declare a parameter using `Annotated[..., Depends(your_dep)]`.
- 0.168.4:tutorial/dependencies/index.md#dependencies-dependencies-first-steps-first-steps-import-depends-import-depends:0 — Dependencies { #dependencies } > First Steps { #first-steps } > Import `Depends` { #import-depends }  ```python from typing import Annotated  from fastapi import Depends, FastAPI  app = FastAPI()  async def common_parameters(q: str | None = None, skip: int = 0...

## q021 (single, v0.168.4)
**Q:** How do I run cleanup code like closing a database session after a request finishes using a dependency?
**Draft ref:** Use `yield` inside the dependency and put the cleanup logic in a `finally` block.
- 0.168.4:tutorial/dependencies/dependencies-with-yield.md#dependencies-with-yield-dependencies-with-yield-a-database-dependency-with-yield-a-database-dependency-with-yield:0 — Dependencies with yield { #dependencies-with-yield } > A database dependency with `yield` { #a-database-dependency-with-yield }  For example, you could use this to create a database session and close it after finishing.  Only the code prior to and including th...

## q022 (single, v0.168.4)
**Q:** How do I apply a dependency to every endpoint across my entire FastAPI app?
**Draft ref:** Pass `dependencies=[Depends(...)]` when instantiating `FastAPI(...)`.
- 0.168.4:tutorial/dependencies/global-dependencies.md#global-dependencies-global-dependencies:0 — Global Dependencies { #global-dependencies }  For some types of applications you might want to add dependencies to the whole application.  Similar to the way you can [add `dependencies` to the *path operation decorators*](dependencies-in-path-operation-decorat...

## q023 (single, v0.168.4)
**Q:** How do I add HTTP middleware to run code before and after every request?
**Draft ref:** Decorate an async function accepting `(request, call_next)` with `@app.middleware("http")` and call `await call_next(request)`.
- 0.168.4:tutorial/middleware.md#middleware-middleware-create-a-middleware-create-a-middleware:0 — Middleware { #middleware } > Create a middleware { #create-a-middleware }  To create a middleware you use the decorator `@app.middleware("http")` on top of a function.  The middleware function receives:  * The `request`. * A function `call_next` that will rece...

## q024 (single, v0.168.4)
**Q:** How do I enable CORS for a frontend running on a different origin?
**Draft ref:** Import `CORSMiddleware` from `fastapi.middleware.cors` and register it with `app.add_middleware(...)` and `allow_origins`.
- 0.168.4:tutorial/cors.md#cors-cross-origin-resource-sharing-cors-cross-origin-resource-sharing-use-corsmiddleware-use-corsmiddleware:0 — CORS (Cross-Origin Resource Sharing) { #cors-cross-origin-resource-sharing } > Use `CORSMiddleware` { #use-corsmiddleware }  You can configure it in your **FastAPI** application using the `CORSMiddleware`.  * Import `CORSMiddleware`. * Create a list of allowed...

## q025 (single, v0.168.4) [HELD-OUT]
**Q:** How do I schedule a function to run after returning the HTTP response?
**Draft ref:** Add a `BackgroundTasks` parameter to the endpoint and call `background_tasks.add_task(func, ...)`.
- 0.168.4:tutorial/background-tasks.md#background-tasks-background-tasks-using-backgroundtasks-using-backgroundtasks:0 — Background Tasks { #background-tasks } > Using `BackgroundTasks` { #using-backgroundtasks }  First, import `BackgroundTasks` and define a parameter in your *path operation function* with a type declaration of `BackgroundTasks`:  ```python from fastapi import B...

## q026 (single, v0.168.4) [HELD-OUT]
**Q:** What client does FastAPI recommend for writing automated endpoint tests, and what package does it require?
**Draft ref:** Use `TestClient` (from `fastapi.testclient`), which requires installing `httpx`.
- 0.168.4:tutorial/testing.md#testing-testing-using-testclient-using-testclient:0 — Testing { #testing } > Using `TestClient` { #using-testclient }  /// note  To use `TestClient`, first install [`httpx`](https://www.python-httpx.org).  Add it to your project:  ```console $ uv add httpx ```  ///  Import `TestClient`.  Create a `TestClient` by ...

## q027 (single, v0.168.4) [HELD-OUT]
**Q:** How do I serve a folder of static files from my FastAPI application?
**Draft ref:** Import `StaticFiles` from `fastapi.staticfiles` and mount it using `app.mount("/static", StaticFiles(directory="static"), name="static")`.
- 0.168.4:tutorial/static-files.md#static-files-static-files-use-staticfiles-use-staticfiles:0 — Static Files { #static-files } > Use `StaticFiles` { #use-staticfiles }  * Import `StaticFiles`. * "Mount" a `StaticFiles()` instance in a specific path.  ```python from fastapi import FastAPI from fastapi.staticfiles import StaticFiles  app = FastAPI()  app.m...

## q028 (single, v0.168.4) [HELD-OUT]
**Q:** How do I change the Swagger UI path or disable ReDoc?
**Draft ref:** Pass `docs_url="/custom"` and `redoc_url=None` to `FastAPI(...)`.
- 0.168.4:tutorial/metadata.md#metadata-and-docs-urls-metadata-and-docs-urls-docs-urls-docs-urls:0 — Metadata and Docs URLs { #metadata-and-docs-urls } > Docs URLs { #docs-urls }  You can configure the two documentation user interfaces included:  * **Swagger UI**: served at `/docs`.     * You can set its URL with the parameter `docs_url`.     * You can disabl...

## q029 (single, v0.168.4) [HELD-OUT]
**Q:** How do I define a WebSocket endpoint in FastAPI?
**Draft ref:** Use `@app.websocket("/ws")` with a `WebSocket` parameter and call `await websocket.accept()`.
- 0.168.4:advanced/websockets.md#websockets-websockets-create-a-websocket-create-a-websocket:0 — WebSockets { #websockets } > Create a `websocket` { #create-a-websocket }  In your **FastAPI** application, create a `websocket`:  ```python from fastapi import FastAPI, WebSocket from fastapi.responses import HTMLResponse  app = FastAPI()  html = """ <!DOCTYP...

## q030 (single, v0.168.4) [HELD-OUT]
**Q:** How do I replace a dependency with a fake implementation during tests?
**Draft ref:** Assign the fake callable in `app.dependency_overrides[original_dep] = override_dep`.
- 0.168.4:advanced/testing-dependencies.md#testing-dependencies-with-overrides-testing-dependencies-with-overrides-overriding-dependencies-during-testing-overriding-dependencies-during-testing-use-the-app-dependency-overrides-attribute-use-the-app-dependency-overrides-attribute:0 — Testing Dependencies with Overrides { #testing-dependencies-with-overrides } > Overriding dependencies during testing { #overriding-dependencies-during-testing } > Use the `app.dependency_overrides` attribute { #use-the-app-dependency-overrides-attribute }  Fo...

## q031 (multi, v0.168.4)
**Q:** How do I define a Pydantic request model and validate a nested list of submodels inside it?
**Draft ref:** Subclass `BaseModel` for both the parent and child models, then type the parent attribute as `list[ChildModel]`.
- 0.168.4:tutorial/body.md#request-body-request-body-create-your-data-model-create-your-data-model:0 — Request Body { #request-body } > Create your data model { #create-your-data-model }  Then you declare your data model as a class that inherits from `BaseModel`.  Use standard Python types for all the attributes:  ```python from fastapi import FastAPI from pyda...
- 0.168.4:tutorial/body-nested-models.md#body-nested-models-body-nested-models-attributes-with-lists-of-submodels-attributes-with-lists-of-submodels:0 — Body - Nested Models { #body-nested-models } > Attributes with lists of submodels { #attributes-with-lists-of-submodels }  You can also use Pydantic models as subtypes of `list`, `set`, etc.:  ```python from fastapi import FastAPI from pydantic import BaseMode...

## q032 (multi, v0.168.4)
**Q:** How do I split endpoints into multiple modules with `APIRouter` and override a dependency when testing them?
**Draft ref:** Import submodules containing `APIRouter` instances into the main app, and set `app.dependency_overrides[dep] = fake_dep` in tests.
- 0.168.4:tutorial/bigger-applications.md#bigger-applications-multiple-files-bigger-applications-multiple-files-the-main-fastapi-the-main-fastapi-import-the-apirouter-import-the-apirouter:0 — Bigger Applications - Multiple Files { #bigger-applications-multiple-files } > The main `FastAPI` { #the-main-fastapi } > Import the `APIRouter` { #import-the-apirouter }  Now we import the other submodules that have `APIRouter`s:  ```python from fastapi impor...
- 0.168.4:advanced/testing-dependencies.md#testing-dependencies-with-overrides-testing-dependencies-with-overrides-overriding-dependencies-during-testing-overriding-dependencies-during-testing-use-the-app-dependency-overrides-attribute-use-the-app-dependency-overrides-attribute:0 — Testing Dependencies with Overrides { #testing-dependencies-with-overrides } > Overriding dependencies during testing { #overriding-dependencies-during-testing } > Use the `app.dependency_overrides` attribute { #use-the-app-dependency-overrides-attribute }  Fo...

## q033 (multi, v0.168.4)
**Q:** How do I apply a shared dependency globally to the app and also run cleanup logic with `yield`?
**Draft ref:** Write the dependency using `yield` and `finally` for teardown, and register it via `FastAPI(dependencies=[Depends(...)])`.
- 0.168.4:tutorial/dependencies/global-dependencies.md#global-dependencies-global-dependencies:0 — Global Dependencies { #global-dependencies }  For some types of applications you might want to add dependencies to the whole application.  Similar to the way you can [add `dependencies` to the *path operation decorators*](dependencies-in-path-operation-decorat...
- 0.168.4:tutorial/dependencies/dependencies-with-yield.md#dependencies-with-yield-dependencies-with-yield-a-database-dependency-with-yield-a-database-dependency-with-yield:0 — Dependencies with yield { #dependencies-with-yield } > A database dependency with `yield` { #a-database-dependency-with-yield }  For example, you could use this to create a database session and close it after finishing.  Only the code prior to and including th...

## q034 (multi, v0.168.4)
**Q:** How do I convert an object with `jsonable_encoder` and return a partial update with `PATCH`?
**Draft ref:** Use `model_dump(exclude_unset=True)` to extract only sent fields for `PATCH`, and `jsonable_encoder()` to convert Pydantic models to JSON-compatible dicts before storing.
- 0.168.4:tutorial/encoder.md#json-compatible-encoder-json-compatible-encoder-using-the-jsonable-encoder-using-the-jsonable-encoder:0 — JSON Compatible Encoder { #json-compatible-encoder } > Using the `jsonable_encoder` { #using-the-jsonable-encoder }  Let's imagine that you have a database `fake_db` that only receives JSON compatible data.  For example, it doesn't receive `datetime` objects, ...
- 0.168.4:tutorial/body-updates.md#body-updates-body-updates-partial-updates-with-patch-partial-updates-with-patch-using-pydantic-s-exclude-unset-parameter-using-pydantics-exclude-unset-parameter:0 — Body - Updates { #body-updates } > Partial updates with `PATCH` { #partial-updates-with-patch } > Using Pydantic's `exclude_unset` parameter { #using-pydantics-exclude-unset-parameter }  If you want to receive partial updates, it's very useful to use the param...

## q035 (multi, v0.168.4) [HELD-OUT]
**Q:** How do I combine custom middleware with `CORSMiddleware` configuration?
**Draft ref:** Use `@app.middleware("http")` for custom request/response logic and `app.add_middleware(CORSMiddleware, allow_origins=...)` for CORS.
- 0.168.4:tutorial/middleware.md#middleware-middleware-create-a-middleware-create-a-middleware:0 — Middleware { #middleware } > Create a middleware { #create-a-middleware }  To create a middleware you use the decorator `@app.middleware("http")` on top of a function.  The middleware function receives:  * The `request`. * A function `call_next` that will rece...
- 0.168.4:tutorial/cors.md#cors-cross-origin-resource-sharing-cors-cross-origin-resource-sharing-use-corsmiddleware-use-corsmiddleware:0 — CORS (Cross-Origin Resource Sharing) { #cors-cross-origin-resource-sharing } > Use `CORSMiddleware` { #use-corsmiddleware }  You can configure it in your **FastAPI** application using the `CORSMiddleware`.  * Import `CORSMiddleware`. * Create a list of allowed...

## q036 (exact_term, v0.168.4)
**Q:** How do I disable underscore conversion in `Header` using `convert_underscores=False`?
**Draft ref:** Pass `convert_underscores=False` to `Header(...)` so underscores in the Python parameter name are not converted to hyphens.
- 0.168.4:tutorial/header-params.md#header-parameters-header-parameters-automatic-conversion-automatic-conversion:0 — Header Parameters { #header-parameters } > Automatic conversion { #automatic-conversion }  `Header` has a little extra functionality on top of what `Path`, `Query` and `Cookie` provide.  Most of the standard headers are separated by a "hyphen" character, also ...

## q037 (exact_term, v0.168.4)
**Q:** What does `RequestValidationError` let you override in FastAPI error handling?
**Draft ref:** Decorating a handler with `@app.exception_handler(RequestValidationError)` lets you customize the response returned when request validation fails.
- 0.168.4:tutorial/handling-errors.md#handling-errors-handling-errors-override-the-default-exception-handlers-override-the-default-exception-handlers-override-request-validation-exceptions-override-request-validation-exceptions:0 — Handling Errors { #handling-errors } > Override the default exception handlers { #override-the-default-exception-handlers } > Override request validation exceptions { #override-request-validation-exceptions }  When a request contains invalid data, **FastAPI** ...

## q038 (exact_term, v0.168.4)
**Q:** How do I declare a query parameter with a hyphenated name like `item-query` using `alias=`?
**Draft ref:** Pass `alias="item-query"` to `Query(alias="item-query")`.
- 0.168.4:tutorial/query-params-str-validations.md#query-parameters-and-string-validations-query-parameters-and-string-validations-alias-parameters-alias-parameters:0 — Query Parameters and String Validations { #query-parameters-and-string-validations } > Alias parameters { #alias-parameters }  Imagine that you want the parameter to be `item-query`.  Like in:  ``` http://127.0.0.1:8000/items/?item-query=foobaritems ```  But `...

## q039 (exact_term, v0.168.4)
**Q:** How do I document endpoint groups using the `openapi_tags` parameter?
**Draft ref:** Pass a list of tag metadata dictionaries to `FastAPI(openapi_tags=tags_metadata)`.
- 0.168.4:tutorial/metadata.md#metadata-and-docs-urls-metadata-and-docs-urls-metadata-for-tags-metadata-for-tags:0 — Metadata and Docs URLs { #metadata-and-docs-urls } > Metadata for tags { #metadata-for-tags }  You can also add additional metadata for the different tags used to group your path operations with the parameter `openapi_tags`.  It takes a list containing one dic...
- 0.168.4:tutorial/metadata.md#metadata-and-docs-urls-metadata-and-docs-urls-metadata-for-tags-metadata-for-tags-create-metadata-for-tags-create-metadata-for-tags:0 — Metadata and Docs URLs { #metadata-and-docs-urls } > Metadata for tags { #metadata-for-tags } > Create metadata for tags { #create-metadata-for-tags }  Let's try that in an example with tags for `users` and `items`.  Create metadata for your tags and pass it t...

## q040 (exact_term, v0.168.4) [HELD-OUT]
**Q:** How do I stream a generator response with `StreamingResponse`?
**Draft ref:** Return a `StreamingResponse` wrapping an async generator or normal generator/iterator.
- 0.168.4:advanced/custom-response.md#custom-response-html-stream-file-others-custom-response-html-stream-file-others-available-responses-available-responses-streamingresponse-streamingresponse:0 — Custom Response - HTML, Stream, File, others { #custom-response-html-stream-file-others } > Available responses { #available-responses } > `StreamingResponse` { #streamingresponse }  Takes an async generator or a normal generator/iterator (a function with `yie...

## q041 (version_sensitive, v0.99.1)
**Q:** In FastAPI 0.99.1, how do I declare example request data on a Pydantic model using `schema_extra`?
**Draft ref:** In Pydantic v1 (FastAPI 0.99.1), define an inner `class Config` with `schema_extra = {"example": ...}`.
- 0.99.1:tutorial/schema-extra-example.md#declare-request-example-data-pydantic-schema-extra:0 — Declare Request Example Data > Pydantic `schema_extra`  You can declare `examples` for a Pydantic model using `Config` and `schema_extra`, as described in <a href="https://pydantic-docs.helpmanual.io/usage/schema/#schema-customization" class="external-link" ta...

## q042 (version_sensitive, v0.168.4)
**Q:** In FastAPI 0.168.4, how do I add extra JSON Schema example data to a Pydantic model?
**Draft ref:** Use `model_config = {"json_schema_extra": {"examples": [...]}}` on the Pydantic model.
- 0.168.4:tutorial/schema-extra-example.md#declare-request-example-data-declare-request-example-data-extra-json-schema-data-in-pydantic-models-extra-json-schema-data-in-pydantic-models:0 — Declare Request Example Data { #declare-request-example-data } > Extra JSON Schema data in Pydantic models { #extra-json-schema-data-in-pydantic-models }  You can declare `examples` for a Pydantic model that will be added to the generated JSON Schema.  ```pyth...

## q043 (version_sensitive, v0.99.1)
**Q:** In FastAPI 0.99.1, where do I import `BaseSettings` from when reading a `.env` file?
**Draft ref:** In FastAPI 0.99.1 (Pydantic v1), import `BaseSettings` directly from `pydantic`.
- 0.99.1:advanced/settings.md#settings-and-environment-variables-settings-in-another-module-read-settings-from-env:0 — Settings and Environment Variables > Settings in another module > Read settings from `.env`  And then update your `config.py` with:  ```Python hl_lines="9-10"  ```python from pydantic import BaseSettings  class Settings(BaseSettings):     app_name: str = "Awes...

## q044 (version_sensitive, v0.168.4)
**Q:** In FastAPI 0.168.4, how do I configure `env_file` in `Settings` using `SettingsConfigDict`?
**Draft ref:** Import `BaseSettings` and `SettingsConfigDict` from `pydantic_settings` and set `model_config = SettingsConfigDict(env_file=".env")`.
- 0.168.4:advanced/settings.md#settings-and-environment-variables-settings-and-environment-variables-reading-a-env-file-reading-a-env-file-read-settings-from-env-read-settings-from-env:0 — Settings and Environment Variables { #settings-and-environment-variables } > Reading a `.env` file { #reading-a-env-file } > Read settings from `.env` { #read-settings-from-env }  And then update your `config.py` with:  ```python from pydantic_settings import ...

## q045 (version_sensitive, v0.99.1) [HELD-OUT]
**Q:** In FastAPI 0.99.1, which Pydantic method is documented for partial `PATCH` updates with `exclude_unset`?
**Draft ref:** In FastAPI 0.99.1, the docs use Pydantic's `.dict(exclude_unset=True)` method.
- 0.99.1:tutorial/body-updates.md#body-updates-partial-updates-with-patch-using-pydantic-s-exclude-unset-parameter:0 — Body - Updates > Partial updates with `PATCH` > Using Pydantic's `exclude_unset` parameter  If you want to receive partial updates, it's very useful to use the parameter `exclude_unset` in Pydantic's model's `.dict()`.  Like `item.dict(exclude_unset=True)`.  T...

## q046 (unanswerable, v0.168.4)
**Q:** What is the capital city of France?
**Draft ref:** *(unanswerable — should abstain)*

## q047 (unanswerable, v0.168.4)
**Q:** How do I configure a Kubernetes HorizontalPodAutoscaler for FastAPI with exact CPU thresholds recommended in the docs?
**Draft ref:** *(unanswerable — should abstain)*

## q048 (unanswerable, v0.168.4)
**Q:** What built-in Django admin URL does FastAPI mount automatically at startup?
**Draft ref:** *(unanswerable — should abstain)*

## q049 (unanswerable, v0.99.1)
**Q:** How do I bake sourdough bread at 450 degrees Fahrenheit?
**Draft ref:** *(unanswerable — should abstain)*

## q050 (unanswerable, v0.168.4) [HELD-OUT]
**Q:** Which FastAPI built-in class sends SMS messages through Twilio natively?
**Draft ref:** *(unanswerable — should abstain)*
